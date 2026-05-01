from __future__ import annotations

import uuid

import httpx

from backend.config import get_settings
from backend.services.document_pipeline.pipeline import DocumentStore, get_document_store
from backend.services.embedding_service import embed_text, embed_texts


SUMMARY_CLASS = "GuanwenSegmentSummary"
TEXT_CLASS = "GuanwenSegmentText"


async def ensure_schema() -> None:
    for class_name, text_field in ((SUMMARY_CLASS, "summary"), (TEXT_CLASS, "original_text")):
        await ensure_class(class_name, text_field)


async def clear_vector_classes() -> dict:
    settings = get_settings()
    deleted: list[str] = []
    async with httpx.AsyncClient(timeout=30) as client:
        for class_name in (SUMMARY_CLASS, TEXT_CLASS):
            response = await client.delete(f"{settings.weaviate_url}/v1/schema/{class_name}")
            if response.status_code in {200, 202, 204, 404}:
                deleted.append(class_name)
            else:
                response.raise_for_status()
    await ensure_schema()
    return {"deleted_classes": deleted, "recreated": [SUMMARY_CLASS, TEXT_CLASS]}


async def ensure_class(class_name: str, text_field: str) -> None:
    settings = get_settings()
    async with httpx.AsyncClient(timeout=30) as client:
        existing = await client.get(f"{settings.weaviate_url}/v1/schema/{class_name}")
        if existing.status_code == 200:
            return
        if existing.status_code != 404:
            existing.raise_for_status()
        response = await client.post(
            f"{settings.weaviate_url}/v1/schema",
            json={
                "class": class_name,
                "vectorizer": "none",
                "properties": [
                    {"name": "segment_id", "dataType": ["int"]},
                    {"name": "parent_id", "dataType": ["int"]},
                    {"name": "stable_id", "dataType": ["text"]},
                    {"name": "document_id", "dataType": ["int"]},
                    {"name": text_field, "dataType": ["text"]},
                    {"name": "filename", "dataType": ["text"]},
                    {"name": "title", "dataType": ["text"]},
                    {"name": "parent_title", "dataType": ["text"]},
                    {"name": "parent_summary", "dataType": ["text"]},
                    {"name": "validity_status", "dataType": ["text"]},
                    {"name": "segment_index", "dataType": ["int"]},
                ],
            },
        )
        response.raise_for_status()


async def index_store_vectors(
    store: DocumentStore | None = None,
    batch_size: int = 10,
    segment_ids: set[int] | None = None,
) -> dict:
    store = store or get_document_store()
    await ensure_schema()
    summary_result = await index_vector_class(store, SUMMARY_CLASS, "summary", batch_size, segment_ids=segment_ids)
    text_result = await index_vector_class(store, TEXT_CLASS, "original_text", batch_size, segment_ids=segment_ids)
    return {
        "summary_vectors": summary_result["indexed"],
        "text_vectors": text_result["indexed"],
        "summary_errors": summary_result["errors"],
        "text_errors": text_result["errors"],
    }


async def index_vector_class(
    store: DocumentStore,
    class_name: str,
    text_field: str,
    batch_size: int,
    segment_ids: set[int] | None = None,
) -> int:
    settings = get_settings()
    segments = [segment for segment in store.segments.values() if segment_ids is None or segment.id in segment_ids]
    indexed = 0
    errors: list[dict] = []
    async with httpx.AsyncClient(timeout=120) as client:
        for start in range(0, len(segments), batch_size):
            batch = segments[start : start + batch_size]
            try:
                indexed += await index_vector_batch(client, settings.weaviate_url, store, class_name, text_field, batch)
            except Exception as exc:
                for segment in batch:
                    try:
                        indexed += await index_vector_batch(client, settings.weaviate_url, store, class_name, text_field, [segment])
                    except Exception as item_exc:
                        errors.append(
                            {
                                "class": class_name,
                                "segment_id": segment.id,
                                "stable_id": segment.stable_id,
                                "error": str(item_exc),
                            }
                        )
                        if len(errors) >= 20:
                            return {"indexed": indexed, "errors": errors}
                errors.append({"class": class_name, "batch_start": start, "batch_error": str(exc)})
                errors = errors[:20]
    return {"indexed": indexed, "errors": errors}


async def index_vector_batch(
    client: httpx.AsyncClient,
    weaviate_url: str,
    store: DocumentStore,
    class_name: str,
    text_field: str,
    batch,
) -> int:
    rows = []
    for segment in batch:
        doc = store.get_document(segment.document_id)
        if not doc:
            continue
        text = embedding_text_for(segment, text_field)
        if not text:
            continue
        rows.append((segment, doc, text))
    if not rows:
        return 0

    vectors = await embed_texts([row[2] for row in rows])
    objects = []
    for (segment, doc, text), vector in zip(rows, vectors, strict=False):
        parent = store.get_parent_segment(segment.parent_id)
        properties = {
            "segment_id": segment.id,
            "stable_id": segment.stable_id,
            "document_id": segment.document_id,
            text_field: text,
            "filename": doc.filename,
            "title": doc.title,
            "parent_title": parent.title if parent else None,
            "parent_summary": parent.summary if parent else None,
            "validity_status": doc.validity_status,
            "segment_index": segment.segment_index,
        }
        if segment.parent_id is not None:
            properties["parent_id"] = segment.parent_id
        objects.append(
            {
                "class": class_name,
                "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"{class_name}:{segment.stable_id}")),
                "properties": properties,
                "vector": vector,
            }
        )
    response = await client.post(f"{weaviate_url}/v1/batch/objects", json={"objects": objects})
    response.raise_for_status()
    return len(objects)


def embedding_text_for(segment, text_field: str) -> str:
    store = get_document_store()
    doc = store.get_document(segment.document_id)
    parent = store.get_parent_segment(segment.parent_id)
    context = "\n".join(
        [
            f"文档标题：{doc.title if doc else ''}",
            f"发文字号：{doc.regulation_number if doc else ''}",
            f"父段标题：{parent.title if parent else ''}",
            f"父段摘要：{parent.summary if parent else ''}",
            f"父段关键词：{' '.join(parent.keywords or []) if parent else ''}",
            f"子段关键词：{' '.join(segment.keywords or [])}",
        ]
    )
    if text_field == "summary":
        text = f"{context}\n子段摘要：{segment.summary or ''}\n子段原文：{segment.original_text[:1200]}".strip()
    else:
        text = f"{context}\n子段原文：{getattr(segment, text_field) or ''}".strip()
    return text[:6000]


async def search_vectors(
    path_name: str,
    query: str,
    top_k: int,
    allowed_segment_ids: set[int] | None = None,
    query_vector: list[float] | None = None,
):
    from backend.services.retrieval.multi_path import Candidate

    settings = get_settings()
    class_name = SUMMARY_CLASS if path_name in {"vector_on_summary", "tag_summary_vector"} else TEXT_CLASS
    vector = query_vector or await embed_text(query)
    where_clause = ""
    if allowed_segment_ids:
        operands = [{"path": ["segment_id"], "operator": "Equal", "valueInt": segment_id} for segment_id in allowed_segment_ids]
        where_clause = f", where: {{operator: Or, operands: {operands}}}"
    body = {
        "query": f"""
        {{
          Get {{
            {class_name}(nearVector: {{vector: {vector}}}, limit: {top_k}{where_clause}) {{
              segment_id
              _additional {{ distance }}
            }}
          }}
        }}
        """
    }
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(f"{settings.weaviate_url}/v1/graphql", json=body)
        response.raise_for_status()
        rows = response.json().get("data", {}).get("Get", {}).get(class_name, [])

    store = get_document_store()
    candidates: list[Candidate] = []
    for rank, row in enumerate(rows, start=1):
        segment = store.segments.get(row.get("segment_id"))
        if not segment:
            continue
        distance = float(row.get("_additional", {}).get("distance", 1.0))
        score = max(0.0, 1.0 - distance)
        candidate = Candidate(segment=segment, score=score, source_paths=[path_name])
        candidate.rank_in_path[path_name] = rank
        candidate.raw_scores[path_name] = round(score, 4)
        candidates.append(candidate)
    return candidates
