from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import func, select

from backend.config import get_settings
from backend.db.session import AsyncSessionLocal
from backend.models.document import DocumentModel
from backend.models.ingestion_run import IngestionRunModel
from backend.models.segment import SegmentModel
from backend.services.document_pipeline.ingestion import read_text_file


TOOL_TEMPLATES: list[dict[str, Any]] = [
    {
        "name": "knowledge_query",
        "label": "知识库片段检索",
        "category": "rag",
        "enabled": True,
        "description": "检索本地海关政策法规片段，用于政策问答和依据引用。",
        "input_schema": {"query": "string", "top_k": "integer", "max_candidates": "integer"},
        "output_schema": {"sources": "array", "documents": "array", "path_details": "object"},
        "answer_policy": "允许模型基于召回片段生成答案，但必须引用本地命中的片段。",
    },
    {
        "name": "knowledge_stats",
        "label": "知识库统计",
        "category": "metadata",
        "enabled": True,
        "description": "回答知识库文件数、已入库文档数、片段数、入库状态分布等统计问题。",
        "input_schema": {},
        "output_schema": {"source_files": "integer", "ingested_documents": "integer", "segments": "integer"},
        "answer_policy": "直接使用工具返回统计，禁止模型估算数量。",
    },
    {
        "name": "document_lookup",
        "label": "文档查找",
        "category": "metadata",
        "enabled": True,
        "description": "按标题、文件名、发文字号或路径查找文档候选。",
        "input_schema": {"query": "string", "limit": "integer"},
        "output_schema": {"items": "array", "total": "integer"},
        "answer_policy": "列出命中的文档候选，不编造不存在的文件。",
    },
    {
        "name": "document_fulltext",
        "label": "全文预览",
        "category": "viewer",
        "enabled": True,
        "description": "为全文类问题定位文档，并返回前端预览动作；不把全文交给模型输出。",
        "input_schema": {"query": "string", "document_id": "integer", "relative_path": "string"},
        "output_schema": {"frontend_actions": "array", "candidates": "array"},
        "answer_policy": "只触发前端全文预览，模型不得输出全文。",
    },
    {
        "name": "document_list_by_filter",
        "label": "按条件列文档",
        "category": "metadata",
        "enabled": True,
        "description": "按发布部门、年份、时效性、法规类别、关键词列出文档。",
        "input_schema": {
            "query": "string",
            "issuing_authority": "string",
            "validity_status": "string",
            "year": "integer",
            "category": "string",
            "limit": "integer",
        },
        "output_schema": {"items": "array", "total": "integer"},
        "answer_policy": "返回结构化文件列表；需要总结时再交给模型概括。",
    },
    {
        "name": "source_file_status",
        "label": "源文件入库状态",
        "category": "operations",
        "enabled": True,
        "description": "统计和列出未入库、失败、已完成的源文件状态。",
        "input_schema": {"status": "pending/completed/failed/all", "limit": "integer"},
        "output_schema": {"items": "array", "counts": "object"},
        "answer_policy": "直接报告真实入库状态。",
    },
    {
        "name": "declaration_query",
        "label": "报关单查询",
        "category": "external",
        "enabled": False,
        "description": "查询报关单状态；当前未接入报关业务系统。",
        "input_schema": {"declaration_no": "string"},
        "output_schema": {"status": "string", "message": "string"},
        "answer_policy": "未接入时必须说明能力边界。",
    },
    {
        "name": "commodity_classify",
        "label": "商品归类辅助",
        "category": "external",
        "enabled": False,
        "description": "商品归类辅助；当前未接入税则/归类知识库。",
        "input_schema": {"product_name": "string", "material": "string", "usage": "string"},
        "output_schema": {"status": "string", "required_inputs": "array"},
        "answer_policy": "未接入时不能给出正式税号。",
    },
]


def list_tool_templates() -> list[dict[str, Any]]:
    overrides = load_tool_settings()
    return [{**tool, "enabled": overrides.get(tool["name"], tool.get("enabled", True))} for tool in TOOL_TEMPLATES]


def enabled_tool_names() -> set[str]:
    return {tool["name"] for tool in list_tool_templates() if tool.get("enabled", True)}


def tool_prompt_catalog() -> str:
    rows = []
    for index, tool in enumerate(list_tool_templates(), start=1):
        if not tool.get("enabled", True):
            continue
        rows.append(f"{index}. {tool['name']}：{tool['description']} 策略：{tool['answer_policy']}")
    return "\n".join(rows)


async def execute_registered_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name not in enabled_tool_names():
        raise PermissionError(name)
    if name == "knowledge_stats":
        return await knowledge_stats()
    if name == "document_lookup":
        return await document_lookup(str(arguments.get("query") or ""), int(arguments.get("limit") or 10))
    if name == "document_fulltext":
        return await document_fulltext_action(arguments)
    if name == "document_list_by_filter":
        return await document_list_by_filter(arguments)
    if name == "source_file_status":
        return await source_file_status(str(arguments.get("status") or "pending"), int(arguments.get("limit") or 50))
    raise KeyError(name)


def update_tool_enabled(name: str, enabled: bool) -> dict[str, Any]:
    known = {tool["name"] for tool in TOOL_TEMPLATES}
    if name not in known:
        raise KeyError(name)
    settings = load_tool_settings()
    settings[name] = enabled
    save_tool_settings(settings)
    return next(tool for tool in list_tool_templates() if tool["name"] == name)


def load_tool_settings() -> dict[str, bool]:
    path = tool_settings_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    tools = data.get("tools", {})
    if not isinstance(tools, dict):
        return {}
    return {str(name): bool(enabled) for name, enabled in tools.items()}


def save_tool_settings(settings: dict[str, bool]) -> None:
    path = tool_settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"tools": settings}, ensure_ascii=False, indent=2), encoding="utf-8")


def tool_settings_path() -> Path:
    return get_settings().project_root / "data" / "processed" / "tool-settings.json"


async def knowledge_stats() -> dict[str, Any]:
    root = get_settings().source_dir_path
    source_files = list_source_files(root)
    async with AsyncSessionLocal() as session:
        documents = await session.scalar(select(func.count(DocumentModel.id)))
        segments = await session.scalar(select(func.count(SegmentModel.id)))
        completed = await session.scalar(select(func.count(DocumentModel.id)).where(DocumentModel.status == "completed"))
        failed_runs = await session.scalar(select(func.count(IngestionRunModel.id)).where(IngestionRunModel.status == "failed"))
    ingested = int(documents or 0)
    payload = {
        "tool_name": "knowledge_stats",
        "source_files": len(source_files),
        "ingested_documents": ingested,
        "segments": int(segments or 0),
        "completed": int(completed or 0),
        "failed_runs": int(failed_runs or 0),
        "pending_source_files": max(0, len(source_files) - ingested),
    }
    payload["answer_hint"] = (
        f"当前源目录有 {payload['source_files']} 个可处理文件，数据库已入库文档 {payload['ingested_documents']} 个，"
        f"片段 {payload['segments']} 个，待入库约 {payload['pending_source_files']} 个。"
    )
    return payload


async def document_lookup(query: str, limit: int = 10) -> dict[str, Any]:
    normalized = clean_document_query(query)
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(DocumentModel).order_by(DocumentModel.id))
        rows = result.scalars().all()
    items = [document_summary(row) for row in rows if document_matches(row, normalized)]
    items = items[: max(1, min(limit, 50))]
    return {
        "tool_name": "document_lookup",
        "query": query,
        "normalized_query": normalized,
        "items": items,
        "total": len(items),
        "answer_hint": format_document_candidates(items, "找到以下文档候选："),
    }


async def document_fulltext_action(arguments: dict[str, Any]) -> dict[str, Any]:
    document_id = arguments.get("document_id")
    relative_path = arguments.get("relative_path")
    query = str(arguments.get("query") or "")
    candidates: list[dict[str, Any]] = []
    if document_id:
        doc = await get_document_by_id(int(document_id))
        if doc:
            candidates = [document_summary(doc)]
    elif relative_path:
        doc = await get_document_by_relative_path(str(relative_path))
        if doc:
            candidates = [document_summary(doc)]
    else:
        lookup = await document_lookup(query, limit=8)
        candidates = lookup["items"]

    if len(candidates) == 1:
        item = candidates[0]
        action = {
            "type": "document_preview",
            "document_id": item.get("document_id"),
            "relative_path": item.get("relative_path"),
            "title": item.get("title") or item.get("filename"),
            "preview_url": f"/api/v1/tools/document-fulltext?document_id={item.get('document_id')}",
        }
        return {
            "tool_name": "document_fulltext",
            "status": "preview_ready",
            "document": item,
            "frontend_actions": [action],
            "answer_hint": f"已找到《{action['title']}》，已在全文预览中打开。",
        }
    return {
        "tool_name": "document_fulltext",
        "status": "multiple_candidates" if candidates else "not_found",
        "candidates": candidates,
        "frontend_actions": [],
        "answer_hint": format_document_candidates(candidates, "找到多个候选，请选择一个预览：")
        if candidates
        else "没有找到匹配的文档全文。",
    }


async def document_list_by_filter(arguments: dict[str, Any]) -> dict[str, Any]:
    limit = max(1, min(int(arguments.get("limit") or 50), 200))
    query = clean_document_query(str(arguments.get("query") or ""))
    year = arguments.get("year")
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(DocumentModel).order_by(DocumentModel.publish_date.desc().nullslast(), DocumentModel.id))
        rows = result.scalars().all()
    items = []
    for row in rows:
        if query and not document_matches(row, query):
            continue
        if arguments.get("issuing_authority") and str(arguments["issuing_authority"]) not in (row.issuing_authority or ""):
            continue
        if arguments.get("validity_status") and str(arguments["validity_status"]) != (row.validity_status or ""):
            continue
        if arguments.get("category") and str(arguments["category"]) not in (row.regulation_category or ""):
            continue
        if year and (not row.publish_date or row.publish_date.year != int(year)):
            continue
        items.append(document_summary(row))
    sliced = items[:limit]
    return {
        "tool_name": "document_list_by_filter",
        "items": sliced,
        "total": len(items),
        "answer_hint": format_document_candidates(sliced, f"符合条件的文档共 {len(items)} 个："),
    }


async def source_file_status(status: str = "pending", limit: int = 50) -> dict[str, Any]:
    root = get_settings().source_dir_path
    files = list_source_files(root)
    relative_paths = [str(path.relative_to(root)) for path in files]
    latest = await latest_runs(relative_paths)
    counts = {"all": len(files), "completed": 0, "failed": 0, "pending": 0}
    items = []
    for path in files:
        relative_path = str(path.relative_to(root))
        run = latest.get(relative_path)
        run_status = run.get("status") if run else None
        normalized_status = "completed" if run_status == "completed" else "failed" if run_status == "failed" else "pending"
        counts[normalized_status] += 1
        if status != "all" and normalized_status != status:
            continue
        items.append(
            {
                "relative_path": relative_path,
                "filename": path.name,
                "status": normalized_status,
                "error_message": run.get("error_message") if run else None,
            }
        )
    sliced = items[: max(1, min(limit, 200))]
    return {
        "tool_name": "source_file_status",
        "status": status,
        "counts": counts,
        "items": sliced,
        "total": len(items),
        "answer_hint": f"源文件共 {counts['all']} 个，已入库 {counts['completed']} 个，失败 {counts['failed']} 个，未入库 {counts['pending']} 个。",
    }


async def get_fulltext(document_id: int | None = None, relative_path: str | None = None, offset: int = 0, limit: int = 20000) -> dict[str, Any]:
    doc = await get_document_by_id(document_id) if document_id else await get_document_by_relative_path(relative_path or "")
    if not doc:
        raise FileNotFoundError("Document not found")
    text = read_document_text(doc)
    safe_offset = max(0, offset)
    safe_limit = max(1, min(limit, 100000))
    return {
        "document_id": doc.id,
        "title": doc.title,
        "filename": doc.filename,
        "relative_path": doc.relative_path,
        "metadata": document_summary(doc),
        "text": text[safe_offset : safe_offset + safe_limit],
        "char_count": len(text),
        "offset": safe_offset,
        "limit": safe_limit,
        "has_more": safe_offset + safe_limit < len(text),
    }


def read_document_text(doc: DocumentModel) -> str:
    candidates = []
    if doc.file_path:
        candidates.append(Path(doc.file_path))
    if doc.relative_path:
        candidates.append(get_settings().source_dir_path / doc.relative_path)
    for path in candidates:
        if path.exists() and path.is_file():
            return read_text_file(path)
    return ""


async def get_document_by_id(document_id: int | None) -> DocumentModel | None:
    if not document_id:
        return None
    async with AsyncSessionLocal() as session:
        return await session.get(DocumentModel, document_id)


async def get_document_by_relative_path(relative_path: str) -> DocumentModel | None:
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(DocumentModel).where(DocumentModel.relative_path == relative_path).limit(1))
        return result.scalar_one_or_none()


async def latest_runs(relative_paths: list[str]) -> dict[str, dict[str, Any]]:
    if not relative_paths:
        return {}
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(IngestionRunModel)
            .where(IngestionRunModel.relative_path.in_(relative_paths))
            .order_by(IngestionRunModel.relative_path, IngestionRunModel.created_at.desc(), IngestionRunModel.id.desc())
        )
        rows = result.scalars().all()
    latest: dict[str, dict[str, Any]] = {}
    for row in rows:
        if row.relative_path not in latest:
            latest[row.relative_path] = {
                "status": row.status,
                "error_message": row.error_message,
                "created_at": row.created_at.isoformat() if row.created_at else None,
            }
    return latest


def list_source_files(root: Path) -> list[Path]:
    if not root.exists():
        return []
    return sorted([path for path in root.rglob("*") if path.suffix.lower() in {".md", ".txt"}])


def document_matches(row: DocumentModel, query: str) -> bool:
    if not query:
        return True
    haystack = " ".join(
        str(value or "")
        for value in (row.title, row.filename, row.regulation_number, row.relative_path, row.issuing_authority, row.regulation_category)
    )
    return query.lower() in haystack.lower()


def clean_document_query(query: str) -> str:
    cleaned = query.strip()
    for token in ("全文", "原文", "完整内容", "查看", "打开", "预览", "给我", "帮我", "请", "一下", "文件"):
        cleaned = cleaned.replace(token, "")
    cleaned = cleaned.strip(" ：:，,。.!！?？《》“”\"'")
    return cleaned or query.strip()


def document_summary(row: DocumentModel) -> dict[str, Any]:
    return {
        "document_id": row.id,
        "filename": row.filename,
        "relative_path": row.relative_path,
        "title": row.title,
        "issuing_authority": row.issuing_authority,
        "regulation_number": row.regulation_number,
        "publish_date": row.publish_date.isoformat() if row.publish_date else None,
        "effective_date": row.effective_date.isoformat() if row.effective_date else None,
        "validity_status": row.validity_status,
        "effect_level": row.effect_level,
        "regulation_category": row.regulation_category,
        "total_segments": row.total_segments,
        "status": row.status,
    }


def format_document_candidates(items: list[dict[str, Any]], prefix: str) -> str:
    if not items:
        return "没有找到匹配文档。"
    lines = [prefix]
    for index, item in enumerate(items[:10], start=1):
        lines.append(
            f"{index}. {item.get('title') or item.get('filename')}；"
            f"发文字号：{item.get('regulation_number') or '-'}；"
            f"发布日期：{item.get('publish_date') or '-'}；"
            f"状态：{item.get('validity_status') or '-'}"
        )
    return "\n".join(lines)
