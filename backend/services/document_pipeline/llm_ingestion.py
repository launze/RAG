from __future__ import annotations

import hashlib
import asyncio
import re
import time
import traceback
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from backend.models.document import DocumentModel
from backend.models.ingestion_run import IngestionRunModel
from backend.models.segment import ParentSegmentModel, SegmentModel
from backend.models.tag import ParentSegmentTagModel, SegmentTagModel, TagModel
from backend.services.document_pipeline.ingestion import (
    parse_metadata,
    read_text_file,
    sha256_text,
    source_batch_for,
)
from backend.services.document_pipeline.persistence import load_store_from_database, parse_date
from backend.services.document_pipeline.pipeline import DocumentStore
from backend.services.llm_service import chat_json_stream_with_raw
from backend.services.retrieval.es_search import index_store
from backend.services.weaviate_service import index_store_vectors


MAX_BATCH_CHARS = 4500
MAX_BATCH_SENTENCES = 40
MAX_BATCH_RETRIES = 2
FALLBACK_SEGMENT_CHARS = 2200


@dataclass
class NumberedSentence:
    no: int
    text: str


async def ingest_directory_with_llm(
    session: AsyncSession,
    store: DocumentStore,
    root: Path,
    max_files: int | None = None,
    force: bool = False,
    index_vectors: bool = True,
    paths: list[Path] | None = None,
    model_id: str | None = None,
    llm_concurrency: int = 1,
) -> dict:
    llm_concurrency = max(1, min(llm_concurrency, 20))
    started = time.time()
    store.pipeline_status = {
        "status": "running",
        "stage": "llm_ingestion",
        "total_files": 0,
        "processed_files": 0,
        "documents": 0,
        "parent_segments": 0,
        "segments": 0,
        "errors": [],
        "started_at": started,
        "finished_at": None,
        "current_file": None,
        "current_file_index": 0,
        "current_operation": "准备文件列表",
        "current_batch": 0,
        "total_batches": 0,
        "current_batch_sentence_range": None,
        "llm_sse_batches": [],
        "llm_model_id": model_id,
        "llm_concurrency": llm_concurrency,
        "debug_trace": {"files": []},
    }

    files = paths if paths is not None else sorted([p for p in root.rglob("*") if p.suffix.lower() in {".md", ".txt"}])
    if max_files:
        files = files[:max_files]
    store.pipeline_status["total_files"] = len(files)

    if force:
        await session.execute(delete(ParentSegmentTagModel))
        await session.execute(delete(SegmentTagModel))
        await session.execute(delete(SegmentModel))
        await session.execute(delete(ParentSegmentModel))
        await session.execute(delete(DocumentModel))
        await session.commit()

    ingested_documents = 0
    ingested_parent_segments = 0
    ingested_segments = 0
    indexed_segment_ids: set[int] = set()
    for file_index, path in enumerate(files, start=1):
        store.pipeline_status.update(
            {
                "stage": "llm_ingestion",
                "current_file": str(path.relative_to(root)),
                "current_file_index": file_index,
                "current_operation": "读取文件并准备句子编号",
                "current_batch": 0,
                "total_batches": 0,
                "current_batch_sentence_range": None,
                "llm_sse_batches": [],
            }
        )
        try:
            result = await ingest_file_with_llm(
                session,
                path,
                root,
                status=store.pipeline_status,
                model_id=model_id,
                llm_concurrency=llm_concurrency,
            )
            ingested_documents += 1 if result else 0
            ingested_parent_segments += result.get("parent_segments", 0) if result else 0
            ingested_segments += result.get("segments", 0) if result else 0
            indexed_segment_ids.update(result.get("segment_ids", []) if result else [])
            if result and result.get("trace"):
                store.pipeline_status["debug_trace"]["files"].append(result["trace"])
            store.pipeline_status["documents"] = ingested_documents
            store.pipeline_status["parent_segments"] = ingested_parent_segments
            store.pipeline_status["segments"] = ingested_segments
        except Exception as exc:
            await session.rollback()
            error_detail = exception_detail(exc)
            error_trace = {
                "filename": path.name,
                "relative_path": str(path.relative_to(root)),
                "error": error_detail["message"],
                "error_type": error_detail["type"],
                "error_repr": error_detail["repr"],
                "traceback": error_detail["traceback"],
                "duration_ms": error_detail.get("duration_ms", 0),
                "current_operation": store.pipeline_status.get("current_operation"),
                "current_batch": store.pipeline_status.get("current_batch"),
                "total_batches": store.pipeline_status.get("total_batches"),
                "current_batch_sentence_range": store.pipeline_status.get("current_batch_sentence_range"),
                "final_segments": [],
                "batches": [],
            }
            await save_ingestion_run(session, error_trace, status="failed", error_message=error_detail["message"])
            store.pipeline_status["debug_trace"]["files"].append(error_trace)
            store.pipeline_status["errors"].append({"path": str(path), **error_detail})
        finally:
            store.pipeline_status["processed_files"] += 1

    await load_store_from_database(session, store)
    store.pipeline_status.update(
        {
            "status": "running",
            "stage": "indexing",
            "current_operation": "加载数据库并准备索引",
            "current_file": None,
            "current_file_index": len(files),
            "current_batch": 0,
            "total_batches": 0,
            "current_batch_sentence_range": None,
            "llm_sse_batches": [],
            "total_files": len(files),
            "processed_files": len(files),
            "documents": ingested_documents,
            "parent_segments": ingested_parent_segments,
            "segments": ingested_segments,
            "library_documents": len(store.documents),
            "library_parent_segments": len(store.parent_segments),
            "library_segments": len(store.segments),
        }
    )
    store.pipeline_status["current_operation"] = "写入 Elasticsearch 索引"
    try:
        store.pipeline_status["elasticsearch"] = await index_store(store)
    except Exception as exc:
        store.pipeline_status["elasticsearch"] = {"status": "failed", "error": str(exc)}
    if index_vectors:
        try:
            store.pipeline_status["current_operation"] = "写入 Weaviate 向量库"
            store.pipeline_status["weaviate"] = await index_store_vectors(store, segment_ids=indexed_segment_ids or None)
        except Exception as exc:
            store.pipeline_status["weaviate"] = {"status": "failed", "error": str(exc)}
    final_status = "completed_with_errors" if store.pipeline_status["errors"] else "completed"
    store.pipeline_status.update({"status": final_status, "stage": "completed", "current_operation": "完成", "finished_at": time.time()})
    return store.pipeline_status


async def ingest_file_with_llm(
    session: AsyncSession,
    path: Path,
    root: Path,
    status: dict | None = None,
    model_id: str | None = None,
    llm_concurrency: int = 1,
) -> dict | None:
    file_started = time.perf_counter()
    text = read_text_file(path)
    if not text:
        return None
    file_hash = sha256_text(text)
    existing = await session.execute(select(DocumentModel).where(DocumentModel.file_hash == file_hash))
    existing_doc = existing.scalar_one_or_none()
    if existing_doc:
        await session.execute(delete(SegmentModel).where(SegmentModel.document_id == existing_doc.id))
        await session.execute(delete(ParentSegmentModel).where(ParentSegmentModel.document_id == existing_doc.id))
        db_doc_id = existing_doc.id
    else:
        db_doc_id = await upsert_document(session, path, root, text, file_hash)

    tags = await load_tag_options(session)
    numbered = number_sentences(text)
    batches = batch_sentences(numbered)
    if status is not None:
        status.update(
            {
                "current_operation": "调用大模型分段、摘要、关键词和标签",
                "current_batch": 0,
                "total_batches": len(batches),
                "current_batch_sentence_range": None,
                "llm_sse_batches": [],
            }
        )
    file_trace = {
        "filename": path.name,
        "relative_path": str(path.relative_to(root)),
        "char_count": len(text),
        "sentence_count": len(numbered),
        "llm_concurrency": llm_concurrency,
        "numbering": {
            "scheme": "document_global_sentence_number",
            "marker_format": "§SENT_{no}§",
            "first_no": numbered[0].no if numbered else None,
            "last_no": numbered[-1].no if numbered else None,
        },
        "numbered_sentences_preview": [{"no": item.no, "marker": sentence_marker(item.no), "text": item.text} for item in numbered[:80]],
        "batches": [],
        "final_segments": [],
    }
    parent_payloads: list[dict] = []
    segment_payloads: list[dict] = []

    async def process_batch(batch_index: int, batch: list[NumberedSentence]) -> tuple[int, dict, dict]:
        if status is not None:
            status.update(
                {
                    "current_operation": "调用大模型分段、摘要、关键词和标签",
                    "current_batch": batch_index,
                    "total_batches": len(batches),
                    "current_batch_sentence_range": [batch[0].no, batch[-1].no],
                }
            )
        batch_started = time.perf_counter()
        result, llm_trace = await process_batch_with_fallback(
            path.name,
            batch,
            tags,
            batch_index,
            len(batches),
            model_id=model_id,
            status=status,
        )
        llm_trace.update(
            {
                "batch_index": batch_index,
                "sentence_range": [batch[0].no, batch[-1].no],
                "duration_ms": int((time.perf_counter() - batch_started) * 1000),
                "parent_count": len(result.get("parent_segments", [])),
                "segment_count": len(result.get("segments", [])),
            }
        )
        return batch_index, result, llm_trace

    semaphore = asyncio.Semaphore(max(1, llm_concurrency))

    async def process_batch_limited(batch_index: int, batch: list[NumberedSentence]) -> tuple[int, dict, dict]:
        async with semaphore:
            return await process_batch(batch_index, batch)

    batch_results = await asyncio.gather(
        *[process_batch_limited(batch_index, batch) for batch_index, batch in enumerate(batches, start=1)]
    )
    for batch_index, result, llm_trace in sorted(batch_results, key=lambda item: item[0]):
        file_trace["batches"].append(llm_trace)
        for payload in result.get("parent_segments", []):
            payload.setdefault("batch_index", batch_index)
            parent_payloads.append(payload)
        for payload in result.get("segments", []):
            payload.setdefault("batch_index", batch_index)
            segment_payloads.append(payload)

    created_parents = 0
    parent_id_by_key: dict[str, int] = {}
    parent_trace_by_key: dict[str, dict] = {}
    if status is not None:
        status.update({"current_operation": "写入 PostgreSQL 父段"})
    for parent_index, payload in enumerate(parent_payloads, start=1):
        sentence_numbers = normalize_sentence_numbers(payload.get("sentence_numbers", []))
        original_text = join_sentence_numbers(numbered, sentence_numbers) or str(payload.get("original_text", "")).strip()
        if not original_text:
            continue
        content_hash = hashlib.sha256(original_text.encode("utf-8")).hexdigest()
        sentence_range = sentence_range_label(sentence_numbers) or f"{parent_index:04d}"
        stable_id = f"{file_hash[:16]}:parent:{sentence_range}:{content_hash[:12]}"
        parent = ParentSegmentModel(
            stable_id=stable_id,
            document_id=db_doc_id,
            parent_index=parent_index,
            title=clean_optional_string(payload.get("title")),
            summary=str(payload.get("summary", "")).strip()[:2000] or build_local_summary(original_text),
            keywords=[str(item).strip() for item in payload.get("keywords", []) if str(item).strip()][:20],
            keywords_text=" ".join([str(item).strip() for item in payload.get("keywords", []) if str(item).strip()]),
            section_path=payload.get("section_path"),
            article_no=payload.get("article_no") or extract_article_no(original_text),
            original_text=original_text,
            char_count=len(original_text),
            content_hash=content_hash,
            sentence_start=sentence_numbers[0] if sentence_numbers else None,
            sentence_end=sentence_numbers[-1] if sentence_numbers else None,
            metadata_json={
                "parent_key": payload.get("parent_key"),
                "topic_key": payload.get("topic_key"),
                "sentence_numbers": sentence_numbers,
                "sentence_markers": [sentence_marker(number) for number in sentence_numbers[:300]],
                "batch_index": payload.get("batch_index"),
                "segmentation_status": payload.get("segmentation_status", "llm"),
                "segmentation_error": payload.get("segmentation_error"),
                "llm_tags": payload.get("tags", []),
            },
        )
        session.add(parent)
        await session.flush()
        parent_key = str(payload.get("parent_key") or f"P{parent_index}")
        parent_id_by_key[parent_key] = parent.id
        parent_trace_by_key[parent_key] = {
            "parent_id": parent.id,
            "parent_index": parent_index,
            "parent_key": parent_key,
            "title": parent.title,
            "summary": parent.summary,
            "sentence_numbers": sentence_numbers,
            "sentence_markers": [sentence_marker(number) for number in sentence_numbers[:300]],
            "tags": payload.get("tags", []),
        }
        await attach_parent_segment_tags(session, parent.id, payload.get("tags", []))
        created_parents += 1
    file_trace["parent_segments"] = list(parent_trace_by_key.values())

    created_segments = 0
    created_segment_ids: list[int] = []
    if status is not None:
        status.update({"current_operation": "写入 PostgreSQL 片段和标签"})
    for index, payload in enumerate(segment_payloads, start=1):
        sentence_numbers = normalize_sentence_numbers(payload.get("sentence_numbers", []))
        original_text = join_sentence_numbers(numbered, sentence_numbers) or str(payload.get("original_text", "")).strip()
        if not original_text:
            continue
        content_hash = hashlib.sha256(original_text.encode("utf-8")).hexdigest()
        sentence_range = sentence_range_label(sentence_numbers) or f"{index:04d}"
        stable_id = f"{file_hash[:16]}:child:{sentence_range}:{content_hash[:12]}"
        parent_key = str(payload.get("parent_key") or "")
        parent_trace = parent_trace_by_key.get(parent_key, {})
        segment = SegmentModel(
            stable_id=stable_id,
            document_id=db_doc_id,
            parent_id=parent_id_by_key.get(parent_key),
            segment_index=index,
            section_path=payload.get("section_path"),
            article_no=payload.get("article_no"),
            original_text=original_text,
            summary=str(payload.get("summary", "")).strip()[:2000],
            keywords=[str(item).strip() for item in payload.get("keywords", []) if str(item).strip()][:20],
            keywords_text=" ".join([str(item).strip() for item in payload.get("keywords", []) if str(item).strip()]),
            char_count=len(original_text),
            content_hash=content_hash,
            metadata_json={
                "sentence_numbers": sentence_numbers,
                "sentence_marker_start": sentence_marker(sentence_numbers[0]) if sentence_numbers else None,
                "sentence_marker_end": sentence_marker(sentence_numbers[-1]) if sentence_numbers else None,
                "sentence_markers": [sentence_marker(number) for number in sentence_numbers[:200]],
                "batch_index": payload.get("batch_index"),
                "parent_key": parent_key or None,
                "parent_id": parent_id_by_key.get(parent_key),
                "parent_title": parent_trace.get("title"),
                "parent_summary": parent_trace.get("summary"),
                "topic_key": payload.get("topic_key"),
                "segmentation_status": payload.get("segmentation_status", "llm"),
                "segmentation_error": payload.get("segmentation_error"),
                "llm_tags": payload.get("tags", []),
            },
        )
        session.add(segment)
        await session.flush()
        await attach_segment_tags(session, segment.id, payload.get("tags", []))
        created_segments += 1
        created_segment_ids.append(segment.id)
        file_trace["final_segments"].append(
            {
                "segment_id": segment.id,
                "parent_id": segment.parent_id,
                "parent_key": parent_key or None,
                "parent_title": parent_trace.get("title"),
                "segment_index": index,
                "sentence_numbers": sentence_numbers,
                "sentence_markers": [sentence_marker(number) for number in sentence_numbers[:200]],
                "article_no": segment.article_no,
                "section_path": segment.section_path,
                "segmentation_status": payload.get("segmentation_status", "llm"),
                "summary": segment.summary,
                "keywords": segment.keywords,
                "tags": payload.get("tags", []),
                "original_text": original_text,
            }
        )

    await session.execute(
        DocumentModel.__table__.update().where(DocumentModel.id == db_doc_id).values(total_segments=created_segments, status="completed")
    )
    await session.commit()
    file_trace["duration_ms"] = int((time.perf_counter() - file_started) * 1000)
    await save_ingestion_run(session, file_trace, status="completed")
    return {
        "document_id": db_doc_id,
        "parent_segments": created_parents,
        "segments": created_segments,
        "segment_ids": created_segment_ids,
        "trace": file_trace,
    }


async def save_ingestion_run(
    session: AsyncSession,
    trace: dict,
    status: str,
    error_message: str | None = None,
) -> None:
    model = None
    for batch in trace.get("batches", []):
        if batch.get("model"):
            model = batch["model"]
            break
    session.add(
        IngestionRunModel(
            relative_path=trace.get("relative_path", ""),
            filename=trace.get("filename", ""),
            status=status,
            model=model,
            duration_ms=trace.get("duration_ms"),
            segment_count=len(trace.get("final_segments", [])),
            error_message=error_message,
            trace=trace,
        )
    )
    await session.commit()


def exception_detail(exc: Exception) -> dict:
    message = str(exc).strip()
    error_type = exc.__class__.__name__
    error_repr = repr(exc)
    if not message:
        message = f"{error_type}: {error_repr}"
    return {
        "type": error_type,
        "message": message,
        "repr": error_repr,
        "traceback": "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))[-4000:],
    }


async def upsert_document(session: AsyncSession, path: Path, root: Path, text: str, file_hash: str) -> int:
    metadata = parse_metadata(text, path.name)
    stmt = (
        insert(DocumentModel)
        .values(
            filename=path.name,
            file_path=str(path),
            relative_path=str(path.relative_to(root)),
            source_batch=source_batch_for(path, root),
            file_hash=file_hash,
            title=metadata.get("title"),
            issuing_authority=metadata.get("issuing_authority"),
            regulation_number=metadata.get("regulation_number"),
            publish_date=parse_date(metadata.get("publish_date")),
            effective_date=parse_date(metadata.get("effective_date")),
            validity_status=metadata.get("validity_status", "未知"),
            effect_level=metadata.get("effect_level"),
            regulation_category=metadata.get("regulation_category"),
            source_url=metadata.get("source_url"),
            total_segments=0,
            status="processing",
            metadata_json={},
        )
        .on_conflict_do_update(index_elements=[DocumentModel.file_hash], set_={"status": "processing"})
        .returning(DocumentModel.id)
    )
    return (await session.execute(stmt)).scalar_one()


def number_sentences(text: str) -> list[NumberedSentence]:
    text = re.sub(r"\n{3,}", "\n\n", text.strip())
    pieces: list[str] = []
    for block in re.split(r"\n+", text):
        block = block.strip()
        if not block:
            continue
        if is_structural_line(block):
            pieces.append(block)
            continue
        pieces.extend(split_sentence_block(block))
    sentences: list[NumberedSentence] = []
    for piece in pieces:
        cleaned = re.sub(r"\s+", " ", piece).strip()
        if cleaned:
            sentences.append(NumberedSentence(len(sentences) + 1, cleaned))
    return sentences


def split_sentence_block(text: str) -> list[str]:
    parts = re.split(r"(?<=[。！？；;!?])\s*", text)
    sentences: list[str] = []
    for part in parts:
        cleaned = part.strip()
        if not cleaned:
            continue
        if len(cleaned) > 500:
            sub_parts = [item.strip() for item in re.split(r"(?<=[，,；;])\s*", cleaned) if item.strip()]
            sentences.extend(sub_parts or [cleaned])
        else:
            sentences.append(cleaned)
    return sentences


def is_structural_line(text: str) -> bool:
    return bool(
        re.match(
            r"^(#{1,6}\s+|第[一二三四五六七八九十百千万零〇\d]+[章节条]|[一二三四五六七八九十]+、|（[一二三四五六七八九十\d]+）|\d+[.、])",
            text,
        )
    )


def batch_sentences(sentences: list[NumberedSentence]) -> list[list[NumberedSentence]]:
    batches: list[list[NumberedSentence]] = []
    current: list[NumberedSentence] = []
    chars = 0
    for sentence in sentences:
        if current and (chars + len(sentence.text) > MAX_BATCH_CHARS or len(current) >= MAX_BATCH_SENTENCES):
            batches.append(current)
            current = []
            chars = 0
        current.append(sentence)
        chars += len(sentence.text)
    if current:
        batches.append(current)
    return batches


async def load_tag_options(session: AsyncSession) -> list[dict]:
    result = await session.execute(select(TagModel).order_by(TagModel.dimension, TagModel.level, TagModel.id))
    rows = result.scalars().all()
    return [{"id": row.id, "name": row.name, "dimension": row.dimension, "description": row.description or ""} for row in rows]


async def process_batch_with_fallback(
    filename: str,
    batch: list[NumberedSentence],
    tags: list[dict],
    batch_index: int,
    total_batches: int,
    model_id: str | None = None,
    status: dict | None = None,
) -> tuple[dict, dict]:
    errors: list[dict] = []
    for attempt in range(1, MAX_BATCH_RETRIES + 2):
        try:
            parsed, llm_trace = await enrich_batch_with_llm(
                filename,
                batch,
                tags,
                batch_index=batch_index,
                total_batches=total_batches,
                model_id=model_id,
                status=status,
                attempt=attempt,
            )
            normalized = normalize_batch_result(parsed, batch, batch_index=batch_index)
            llm_trace["status"] = "ok"
            llm_trace["attempt"] = attempt
            llm_trace["coverage"] = batch_coverage(normalized.get("segments", []), batch)
            update_llm_sse_status(status, batch_index, {"status": "ok", "attempt": attempt})
            if errors:
                llm_trace["previous_errors"] = errors
            return normalized, llm_trace
        except Exception as exc:
            errors.append(exception_detail(exc))
            update_llm_sse_status(
                status,
                batch_index,
                {
                    "status": "retrying" if attempt <= MAX_BATCH_RETRIES else "failed",
                    "attempt": attempt,
                    "error": errors[-1]["message"],
                },
            )
            if attempt <= MAX_BATCH_RETRIES:
                await asyncio.sleep(min(2 ** (attempt - 1), 4))

    fallback = fallback_result_for_batch(batch, batch_index, errors[-1]["message"] if errors else "batch failed")
    update_llm_sse_status(
        status,
        batch_index,
        {"status": "fallback", "error": errors[-1]["message"] if errors else "batch failed"},
    )
    return fallback, {
        "status": "fallback",
        "model": None,
        "model_id": model_id,
        "model_label": None,
        "attempt": MAX_BATCH_RETRIES + 1,
        "errors": errors,
        "coverage": batch_coverage(fallback["segments"], batch),
    }


async def enrich_batch_with_llm(
    filename: str,
    batch: list[NumberedSentence],
    tags: list[dict],
    batch_index: int,
    total_batches: int,
    model_id: str | None = None,
    status: dict | None = None,
    attempt: int = 1,
) -> tuple[dict, dict]:
    tag_text = "\n".join([f"- id={tag['id']} dimension={tag['dimension']} name={tag['name']}" for tag in tags[:200]])
    sentence_text = "\n".join([f"{sentence_marker(sentence.no)} [句子{sentence.no}] {sentence.text}" for sentence in batch])
    sentence_range = [batch[0].no, batch[-1].no] if batch else [None, None]
    system_prompt = (
        "你是海关政策法规知识库入库助手。请基于带编号的句子完成语义分段、摘要、关键词和标签匹配。"
        "必须只输出 JSON，不要输出 Markdown。"
    )
    user_prompt = f"""
文件名：{filename}
当前批次：第 {batch_index} / {total_batches} 批
本批全局句子编号范围：{sentence_range[0]} 到 {sentence_range[1]}

可选标签：
{tag_text}

带全局编号句子：
{sentence_text}

请输出如下 JSON：
{{
  "parent_segments": [
    {{
      "parent_key": "P1",
      "sentence_numbers": [1, 2, 3, 4],
      "title": "父段标题",
      "topic_key": "稳定主题键",
      "article_no": "第X条或空",
      "section_path": "章/节/条路径或空",
      "summary": "父段摘要，覆盖该主题完整上下文",
      "keywords": ["监管对象", "业务场景"],
      "tags": [{{"id": 1, "confidence": 0.9}}]
    }}
  ],
  "child_segments": [
    {{
      "parent_key": "P1",
      "sentence_numbers": [1, 2],
      "article_no": "第X条或空",
      "section_path": "章/节/条路径或空",
      "summary": "不超过180字的摘要",
      "keywords": ["关键词1", "关键词2"],
      "tags": [{{"id": 1, "confidence": 0.9}}]
    }}
  ]
}}

要求：
1. parent_segments 是较大的语义单元，用于泛召回；child_segments 是精确回答依据。
2. 所有 sentence_numbers 必须使用上面的全局句子编号，例如 {sentence_marker(sentence_range[0]) if sentence_range[0] else "§SENT_1§"} 对应数字 {sentence_range[0] or 1}；不要使用批内相对编号。
3. sentence_numbers 只能来自本批编号范围 {sentence_range[0]} 到 {sentence_range[1]}。
4. 每个 child_segments.parent_key 必须引用某个 parent_segments.parent_key，且子段句子必须落在父段范围内。
5. 父段应覆盖完整主题、章节或连续事项；子段应覆盖材料、条件、期限、处罚、例外、流程步骤等精确规则。
6. keywords 只提取片段核心业务词、法规对象、期限、证件、动作，不要泛化。
7. 标签体系是多维、多级、多选的；父段挂粗标签，子段挂细标签。
8. 即便处于同一 dimension 下，也可以选择多个 tag id；不要为了单选而丢弃相关标签。
9. tags 只能使用可选标签中的 id，每个父段或子段最多 10 个，按相关性从高到低排列。
10. 每批必须覆盖所有句子，不要遗漏重要条款；无法判断时也要放入相邻主题父段和子段。
"""
    update_llm_sse_status(
        status,
        batch_index,
        {
            "status": "starting",
            "attempt": attempt,
            "batch_index": batch_index,
            "total_batches": total_batches,
            "sentence_range": sentence_range,
            "model_id": model_id,
            "chunk_count": 0,
            "received_chars": 0,
            "preview": "",
            "started_at": time.time(),
        },
    )

    async def on_progress(progress: dict) -> None:
        progress_model = progress.get("model") or {}
        update_llm_sse_status(
            status,
            batch_index,
            {
                "status": progress.get("status", "streaming"),
                "attempt": attempt,
                "batch_index": batch_index,
                "total_batches": total_batches,
                "sentence_range": sentence_range,
                "model": progress_model.get("model"),
                "model_id": progress_model.get("id") or model_id,
                "model_label": progress_model.get("label"),
                "elapsed_ms": progress.get("elapsed_ms"),
                "first_chunk_ms": progress.get("first_chunk_ms"),
                "chunk_count": progress.get("chunk_count", 0),
                "received_chars": progress.get("received_chars", 0),
                "preview": progress.get("preview", ""),
                "finish_reason": progress.get("finish_reason"),
            },
        )

    parsed, raw, model, stream_trace = await chat_json_stream_with_raw(
        system_prompt,
        user_prompt,
        model_id=model_id,
        on_progress=on_progress,
    )
    return parsed, {
        "model": model["model"],
        "model_id": model["id"],
        "model_label": model["label"],
        "stream": stream_trace,
        "system_prompt": system_prompt,
        "user_prompt": user_prompt,
        "raw_response": raw,
        "parsed_response": parsed,
    }


def update_llm_sse_status(status: dict | None, batch_index: int, patch: dict) -> None:
    if status is None:
        return
    batches = status.setdefault("llm_sse_batches", [])
    existing = next((item for item in batches if item.get("batch_index") == batch_index), None)
    if existing is None:
        existing = {"batch_index": batch_index}
        batches.append(existing)
    existing.update({key: value for key, value in patch.items() if value is not None})
    existing["updated_at"] = time.time()
    status["llm_sse_batches"] = sorted(batches, key=lambda item: item.get("batch_index", 0))


def join_sentence_numbers(sentences: list[NumberedSentence], numbers: list[int]) -> str:
    lookup = {sentence.no: sentence.text for sentence in sentences}
    return "\n".join([lookup[number] for number in sorted(dict.fromkeys(numbers)) if number in lookup]).strip()


def sentence_marker(number: int | None) -> str | None:
    if number is None:
        return None
    return f"§SENT_{number}§"


def sentence_range_label(numbers: list[int]) -> str | None:
    if not numbers:
        return None
    normalized = sorted(dict.fromkeys(numbers))
    return f"{normalized[0]:06d}-{normalized[-1]:06d}"


def normalize_batch_result(parsed: dict, batch: list[NumberedSentence], batch_index: int) -> dict:
    if not isinstance(parsed, dict):
        raise ValueError(f"LLM batch result must be a JSON object, got {type(parsed).__name__}")
    raw_parents = parsed.get("parent_segments")
    raw_children = parsed.get("child_segments")
    if not isinstance(raw_parents, list) or not isinstance(raw_children, list):
        raise ValueError("LLM batch result must contain parent_segments and child_segments lists")

    allowed = {sentence.no for sentence in batch}
    parents: list[dict] = []
    parent_ranges: dict[str, set[int]] = {}
    for index, raw in enumerate(raw_parents, start=1):
        if not isinstance(raw, dict):
            continue
        numbers = [number for number in normalize_payload_sentence_numbers(raw) if number in allowed]
        if not numbers:
            continue
        parent_key = scoped_parent_key(batch_index, raw.get("parent_key") or f"P{index}")
        parent_ranges[parent_key] = set(numbers)
        parents.append(
            {
                "parent_key": parent_key,
                "sentence_numbers": numbers,
                "title": clean_optional_string(raw.get("title")),
                "topic_key": clean_optional_string(raw.get("topic_key")),
                "article_no": clean_optional_string(raw.get("article_no")),
                "section_path": clean_optional_string(raw.get("section_path") or raw.get("title")),
                "summary": clean_summary(raw.get("summary") or raw.get("title"), batch, numbers),
                "keywords": clean_keywords(raw.get("keywords") or raw.get("tags")),
                "tags": raw.get("tags", []) if isinstance(raw.get("tags"), list) else [],
                "segmentation_status": "llm",
            }
        )

    children: list[dict] = []
    used_child_numbers: set[int] = set()
    for raw in raw_children:
        if not isinstance(raw, dict):
            continue
        parent_key = scoped_parent_key(batch_index, raw.get("parent_key") or "")
        numbers = [number for number in normalize_payload_sentence_numbers(raw) if number in allowed and number not in used_child_numbers]
        if not numbers:
            continue
        if parent_key not in parent_ranges:
            parent_key = find_covering_parent_key(parent_ranges, numbers) or ""
        if not parent_key:
            continue
        numbers = [number for number in numbers if number in parent_ranges[parent_key]]
        if not numbers:
            continue
        used_child_numbers.update(numbers)
        children.append(
            {
                "parent_key": parent_key,
                "sentence_numbers": numbers,
                "topic_key": clean_optional_string(raw.get("topic_key")),
                "article_no": clean_optional_string(raw.get("article_no")),
                "section_path": clean_optional_string(raw.get("section_path")),
                "summary": clean_summary(raw.get("summary"), batch, numbers),
                "keywords": clean_keywords(raw.get("keywords") or raw.get("tags")),
                "tags": raw.get("tags", []) if isinstance(raw.get("tags"), list) else [],
                "segmentation_status": "llm",
            }
        )

    parents, children = fill_missing_parent_child_payloads(parents, children, batch, batch_index)
    parents.sort(key=lambda item: min(item["sentence_numbers"]))
    children.sort(key=lambda item: min(item["sentence_numbers"]))
    return {"parent_segments": parents, "segments": children}


def normalize_payload_sentence_numbers(payload: dict) -> list[int]:
    values = payload.get("sentence_numbers")
    if values is None:
        start = parse_sentence_number(payload.get("start"))
        end = parse_sentence_number(payload.get("end"))
        if start is not None and end is not None:
            if end < start:
                start, end = end, start
            values = list(range(start, end + 1))
    return normalize_sentence_numbers(values or [])


def normalize_sentence_numbers(values) -> list[int]:
    if isinstance(values, (str, int, float)):
        values = [values]
    if not isinstance(values, list):
        return []
    normalized: list[int] = []
    for value in values:
        number = parse_sentence_number(value)
        if number is not None and number > 0 and number not in normalized:
            normalized.append(number)
    return sorted(normalized)


def parse_sentence_number(value) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        match = re.search(r"SENT[_-]?(\d+)", value, flags=re.I)
        if match:
            return int(match.group(1))
        match = re.search(r"\d+", value)
        if match:
            return int(match.group(0))
    return None


def fill_missing_parent_child_payloads(
    parents: list[dict],
    children: list[dict],
    batch: list[NumberedSentence],
    batch_index: int,
) -> tuple[list[dict], list[dict]]:
    child_covered = {number for payload in children for number in payload.get("sentence_numbers", [])}
    missing = [sentence for sentence in batch if sentence.no not in child_covered]
    if not missing:
        return parents, children
    fallback = fallback_result_for_sentences(missing, batch_index=batch_index, reason="coverage_fill")
    return parents + fallback["parent_segments"], children + fallback["segments"]


def fallback_result_for_batch(batch: list[NumberedSentence], batch_index: int, reason: str) -> dict:
    return fallback_result_for_sentences(batch, batch_index=batch_index, reason=reason)


def fallback_result_for_sentences(sentences: list[NumberedSentence], batch_index: int, reason: str) -> dict:
    parent_payloads: list[dict] = []
    child_payloads: list[dict] = []
    current: list[NumberedSentence] = []
    chars = 0
    for sentence in sentences:
        if current and chars + len(sentence.text) > FALLBACK_SEGMENT_CHARS:
            parent, child = fallback_parent_child_payload(current, batch_index, len(parent_payloads) + 1, reason)
            parent_payloads.append(parent)
            child_payloads.append(child)
            current = []
            chars = 0
        current.append(sentence)
        chars += len(sentence.text)
    if current:
        parent, child = fallback_parent_child_payload(current, batch_index, len(parent_payloads) + 1, reason)
        parent_payloads.append(parent)
        child_payloads.append(child)
    return {"parent_segments": parent_payloads, "segments": child_payloads}


def fallback_parent_child_payload(sentences: list[NumberedSentence], batch_index: int, local_index: int, reason: str) -> tuple[dict, dict]:
    numbers = [sentence.no for sentence in sentences]
    text = "\n".join(sentence.text for sentence in sentences)
    parent_key = scoped_parent_key(batch_index, f"F{local_index}")
    base = {
        "parent_key": parent_key,
        "sentence_numbers": numbers,
        "article_no": extract_article_no(text),
        "section_path": None,
        "summary": build_local_summary(text),
        "keywords": [],
        "tags": [],
        "segmentation_status": "fallback",
        "segmentation_error": reason,
    }
    parent = {
        **base,
        "title": "未分段内容",
        "topic_key": "fallback",
    }
    child = {
        **base,
        "topic_key": "fallback",
    }
    return parent, child


def scoped_parent_key(batch_index: int, parent_key) -> str:
    raw = str(parent_key or "").strip()
    if not raw:
        raw = "P1"
    return f"B{batch_index}:{raw}"


def find_covering_parent_key(parent_ranges: dict[str, set[int]], numbers: list[int]) -> str | None:
    number_set = set(numbers)
    best_key = None
    best_overlap = 0
    for parent_key, parent_numbers in parent_ranges.items():
        overlap = len(number_set & parent_numbers)
        if overlap > best_overlap:
            best_key = parent_key
            best_overlap = overlap
    return best_key


def batch_coverage(payloads: list[dict], batch: list[NumberedSentence]) -> dict:
    expected = {sentence.no for sentence in batch}
    covered = {number for payload in payloads for number in normalize_sentence_numbers(payload.get("sentence_numbers", []))}
    return {
        "expected": len(expected),
        "covered": len(expected & covered),
        "missing": sorted(expected - covered),
        "extra": sorted(covered - expected),
    }


def clean_optional_string(value) -> str | None:
    text = str(value or "").strip()
    return text or None


def clean_summary(value, batch: list[NumberedSentence], numbers: list[int]) -> str:
    text = str(value or "").strip()
    if text:
        return text[:2000]
    lookup = {sentence.no: sentence.text for sentence in batch}
    return build_local_summary("\n".join(lookup[number] for number in numbers if number in lookup))


def build_local_summary(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return text[:180]


def clean_keywords(value) -> list[str]:
    if isinstance(value, str):
        items = re.split(r"[,，、;；\s]+", value)
    elif isinstance(value, list):
        items = value
    else:
        items = []
    keywords: list[str] = []
    for item in items:
        text = str(item).strip()
        if text and text not in keywords:
            keywords.append(text)
    return keywords[:20]


def extract_article_no(text: str) -> str | None:
    match = re.search(r"第[一二三四五六七八九十百千万零〇\d]+条", text)
    return match.group(0) if match else None


async def attach_segment_tags(session: AsyncSession, segment_id: int, tags: list[dict]) -> None:
    for tag_id, confidence in normalize_tag_refs(tags):
        session.add(
            SegmentTagModel(
                segment_id=segment_id,
                tag_id=tag_id,
                confidence=confidence,
            )
        )


async def attach_parent_segment_tags(session: AsyncSession, parent_id: int, tags: list[dict]) -> None:
    for tag_id, confidence in normalize_tag_refs(tags):
        session.add(
            ParentSegmentTagModel(
                parent_id=parent_id,
                tag_id=tag_id,
                confidence=confidence,
            )
        )


def normalize_tag_refs(tags: list[dict]) -> list[tuple[int, float]]:
    seen: set[int] = set()
    refs: list[tuple[int, float]] = []
    for tag in tags[:10]:
        if not isinstance(tag, dict):
            continue
        try:
            tag_id = int(tag.get("id"))
        except (TypeError, ValueError):
            continue
        if tag_id in seen:
            continue
        seen.add(tag_id)
        try:
            confidence = float(tag.get("confidence", 1.0) or 1.0)
        except (TypeError, ValueError):
            confidence = 1.0
        refs.append((tag_id, confidence))
    return refs
