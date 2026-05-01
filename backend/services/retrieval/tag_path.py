from __future__ import annotations

from sqlalchemy import select

from backend.db.session import AsyncSessionLocal
from backend.models.tag import ParentSegmentTagModel, SegmentTagModel, TagModel
from backend.schemas.retrieval import RetrievalRequest
from backend.services.document_pipeline.pipeline import get_document_store
from backend.services.retrieval.multi_path import score_text, tokenize
from backend.services.retrieval.query_understanding import QueryUnderstanding
from backend.services.weaviate_service import search_vectors


async def search_tag_summary_path(
    request: RetrievalRequest,
    understanding: QueryUnderstanding,
    top_k: int,
    trace: dict | None = None,
    query_vector: list[float] | None = None,
) -> list[Candidate]:
    from backend.services.retrieval.multi_path import Candidate

    expanded_tag_ids = await expand_tag_ids(understanding.tag_ids or request.tag_filter or [])
    segment_ids, parent_ids = await segment_and_parent_ids_for_tags(expanded_tag_ids)
    if trace is not None:
        trace["tag_summary_vector"] = {
            "input_tag_ids": understanding.tag_ids or request.tag_filter or [],
            "expanded_tag_ids": expanded_tag_ids,
            "tag_candidate_segment_count": len(segment_ids),
            "tag_candidate_parent_count": len(parent_ids),
            "vector_status": "not_started",
            "fallback_status": "not_started",
        }
    if not segment_ids:
        return []

    try:
        vector_candidates = await search_vectors(
            "tag_summary_vector",
            understanding.rewritten_query or request.query,
            top_k=max(top_k * 3, 30),
            allowed_segment_ids=segment_ids,
            query_vector=query_vector,
        )
        if vector_candidates:
            if trace is not None:
                trace["tag_summary_vector"]["vector_status"] = "hit"
                trace["tag_summary_vector"]["vector_result_count"] = len(vector_candidates)
            for candidate in vector_candidates:
                apply_tag_path(candidate, expanded_tag_ids)
            return vector_candidates[:top_k]
    except Exception as exc:
        if trace is not None:
            trace["tag_summary_vector"]["vector_status"] = "failed"
            trace["tag_summary_vector"]["vector_error"] = str(exc)

    results = local_summary_search(segment_ids, request, understanding, expanded_tag_ids, top_k)
    if trace is not None:
        trace["tag_summary_vector"]["fallback_status"] = "used"
        trace["tag_summary_vector"]["fallback_result_count"] = len(results)
    return results


async def expand_tag_ids(tag_ids: list[int]) -> list[int]:
    if not tag_ids:
        return []
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(TagModel))
        rows = result.scalars().all()
    by_id = {row.id: row for row in rows}
    children_by_parent: dict[int | None, list[int]] = {}
    for row in rows:
        children_by_parent.setdefault(row.parent_id, []).append(row.id)

    expanded: set[int] = set()

    def add_ancestors(tag_id: int) -> None:
        current = by_id.get(tag_id)
        while current and current.parent_id:
            expanded.add(current.parent_id)
            current = by_id.get(current.parent_id)

    def add_descendants(tag_id: int) -> None:
        for child_id in children_by_parent.get(tag_id, []):
            expanded.add(child_id)
            add_descendants(child_id)

    for tag_id in tag_ids:
        if tag_id in by_id:
            expanded.add(tag_id)
            add_ancestors(tag_id)
            add_descendants(tag_id)
    return sorted(expanded)


async def segment_and_parent_ids_for_tags(tag_ids: list[int]) -> tuple[set[int], set[int]]:
    if not tag_ids:
        return set(), set()
    async with AsyncSessionLocal() as session:
        segment_result = await session.execute(select(SegmentTagModel.segment_id).where(SegmentTagModel.tag_id.in_(tag_ids)))
        parent_result = await session.execute(select(ParentSegmentTagModel.parent_id).where(ParentSegmentTagModel.tag_id.in_(tag_ids)))
        segment_ids = set(segment_result.scalars().all())
        parent_ids = set(parent_result.scalars().all())
    store = get_document_store()
    for segment in store.segments.values():
        if segment.parent_id in parent_ids:
            segment_ids.add(segment.id)
    return segment_ids, parent_ids


def local_summary_search(
    segment_ids: set[int],
    request: RetrievalRequest,
    understanding: QueryUnderstanding,
    tag_ids: list[int],
    top_k: int,
) -> list[Candidate]:
    from backend.services.retrieval.multi_path import Candidate

    terms = tokenize(" ".join([request.query, understanding.rewritten_query, *understanding.must_terms, *understanding.optional_terms]))
    store = get_document_store()
    candidates: list[Candidate] = []
    for segment_id in segment_ids:
        segment = store.segments.get(segment_id)
        if not segment:
            continue
        doc = store.get_document(segment.document_id)
        if not doc:
            continue
        parent = store.get_parent_segment(segment.parent_id)
        parent_text = f"{parent.title or ''} {parent.summary or ''} {' '.join(parent.keywords or [])}" if parent else ""
        score = score_text(
            terms,
            f"{segment.summary} {parent_text}",
            f"{doc.title or ''} {' '.join(segment.keywords)}",
            semantic=True,
        )
        if score <= 0:
            continue
        source_path = "tag_summary_vector"
        candidate = Candidate(segment=segment, score=score, source_paths=[source_path])
        if parent and parent.id:
            candidate.source_paths.append("parent_tag")
        candidate.raw_scores["tag_summary_vector"] = round(score, 4)
        apply_tag_path(candidate, tag_ids)
        candidates.append(candidate)
    candidates.sort(key=lambda item: item.score, reverse=True)
    for rank, candidate in enumerate(candidates, start=1):
        candidate.rank_in_path["tag_summary_vector"] = rank
    return candidates[:top_k]


def apply_tag_path(candidate: Candidate, tag_ids: list[int]) -> None:
    if "tag_summary_vector" not in candidate.source_paths:
        candidate.source_paths.append("tag_summary_vector")
    candidate.matched_tag_ids = tag_ids
