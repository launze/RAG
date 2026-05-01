from __future__ import annotations

import json

import httpx

from backend.config import get_settings
from backend.services.document_pipeline.pipeline import DocumentStore, get_document_store


INDEX_MAPPING = {
    "settings": {
        "analysis": {
            "analyzer": {
                "guanwen_cn": {
                    "type": "custom",
                    "tokenizer": "standard",
                    "filter": ["lowercase"],
                }
            }
        }
    },
    "mappings": {
        "properties": {
            "segment_id": {"type": "integer"},
            "document_id": {"type": "integer"},
            "parent_id": {"type": "integer"},
            "stable_id": {"type": "keyword"},
            "title": {"type": "text", "analyzer": "guanwen_cn"},
            "parent_title": {"type": "text", "analyzer": "guanwen_cn"},
            "parent_summary": {"type": "text", "analyzer": "guanwen_cn"},
            "filename": {"type": "keyword"},
            "regulation_number": {"type": "text", "analyzer": "guanwen_cn"},
            "validity_status": {"type": "keyword"},
            "summary": {"type": "text", "analyzer": "guanwen_cn"},
            "original_text": {"type": "text", "analyzer": "guanwen_cn"},
            "retrieval_context": {"type": "text", "analyzer": "guanwen_cn"},
            "keywords_text": {"type": "text", "analyzer": "guanwen_cn"},
            "article_no": {"type": "keyword"},
            "segment_index": {"type": "integer"},
        }
    },
}


async def ensure_index() -> None:
    settings = get_settings()
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.head(f"{settings.elasticsearch_url}/{settings.elasticsearch_index}")
        if response.status_code == 404:
            response = await client.put(f"{settings.elasticsearch_url}/{settings.elasticsearch_index}", json=INDEX_MAPPING)
            response.raise_for_status()
        elif response.status_code >= 400:
            response.raise_for_status()


async def clear_index() -> dict:
    settings = get_settings()
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.delete(f"{settings.elasticsearch_url}/{settings.elasticsearch_index}")
        if response.status_code not in {200, 202, 404}:
            response.raise_for_status()
    await ensure_index()
    return {"index": settings.elasticsearch_index, "cleared": True}


async def index_store(store: DocumentStore | None = None) -> dict:
    settings = get_settings()
    store = store or get_document_store()
    await ensure_index()

    lines: list[str] = []
    for segment in store.segments.values():
        doc = store.get_document(segment.document_id)
        if not doc:
            continue
        parent = store.get_parent_segment(segment.parent_id)
        retrieval_context = retrieval_context_for(doc, parent, segment)
        es_id = str(segment.id)
        lines.append(json.dumps({"index": {"_index": settings.elasticsearch_index, "_id": es_id}}, ensure_ascii=False))
        lines.append(
            json.dumps(
                {
                    "segment_id": segment.id,
                    "document_id": segment.document_id,
                    "parent_id": segment.parent_id,
                    "stable_id": segment.stable_id,
                    "title": doc.title,
                    "parent_title": parent.title if parent else None,
                    "parent_summary": parent.summary if parent else None,
                    "filename": doc.filename,
                    "regulation_number": doc.regulation_number,
                    "validity_status": doc.validity_status,
                    "summary": segment.summary,
                    "original_text": segment.original_text,
                    "retrieval_context": retrieval_context,
                    "keywords_text": " ".join(segment.keywords),
                    "article_no": segment.article_no,
                    "segment_index": segment.segment_index,
                },
                ensure_ascii=False,
            )
        )

    if not lines:
        return {"indexed": 0}

    payload = "\n".join(lines) + "\n"
    async with httpx.AsyncClient(timeout=120) as client:
        response = await client.post(
            f"{settings.elasticsearch_url}/_bulk",
            content=payload.encode("utf-8"),
            headers={"Content-Type": "application/x-ndjson"},
        )
        response.raise_for_status()
        data = response.json()
        if data.get("errors"):
            failures = [item for item in data.get("items", []) if item.get("index", {}).get("error")]
            return {"indexed": len(lines) // 2 - len(failures), "errors": failures[:5]}
        await client.post(f"{settings.elasticsearch_url}/{settings.elasticsearch_index}/_refresh")
    return {"indexed": len(lines) // 2}


async def search_es(path_name: str, query: str, top_k: int) -> list[Candidate]:
    from backend.services.retrieval.multi_path import Candidate

    settings = get_settings()
    fields = ["summary^2", "parent_summary^1.8", "retrieval_context^1.6", "keywords_text^1.5", "title^1.3", "parent_title^1.3", "regulation_number^1.2"]
    if path_name == "es_on_text":
        fields = ["original_text^2", "retrieval_context^1.4", "title^1.3", "parent_title^1.2", "keywords_text", "regulation_number^1.2"]

    body = {
        "size": top_k,
        "query": {
            "multi_match": {
                "query": query,
                "fields": fields,
                "type": "best_fields",
                "operator": "or",
            }
        },
    }
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(f"{settings.elasticsearch_url}/{settings.elasticsearch_index}/_search", json=body)
        if response.status_code == 404:
            return []
        response.raise_for_status()
        hits = response.json().get("hits", {}).get("hits", [])

    store = get_document_store()
    candidates: list[Candidate] = []
    for rank, hit in enumerate(hits, start=1):
        segment_id = hit.get("_source", {}).get("segment_id")
        segment = store.segments.get(segment_id)
        if not segment:
            continue
        score = float(hit.get("_score") or 0)
        candidate = Candidate(segment=segment, score=score, source_paths=[path_name])
        candidate.rank_in_path[path_name] = rank
        candidate.raw_scores[path_name] = round(score, 4)
        candidates.append(candidate)
    return candidates


def retrieval_context_for(doc, parent, segment) -> str:
    parent_keywords = " ".join(parent.keywords or []) if parent else ""
    return "\n".join(
        [
            f"文档标题：{doc.title or ''}",
            f"发文字号：{doc.regulation_number or ''}",
            f"效力状态：{doc.validity_status or ''}",
            f"父段标题：{parent.title if parent else ''}",
            f"父段摘要：{parent.summary if parent else ''}",
            f"父段关键词：{parent_keywords}",
            f"子段摘要：{segment.summary or ''}",
            f"子段关键词：{' '.join(segment.keywords or [])}",
            f"条款路径：{segment.section_path or ''} {segment.article_no or ''}",
        ]
    )
