import asyncio
import math
import re
import time
from dataclasses import dataclass, field

from backend.schemas.retrieval import PathResult, RetrievalDebugResponse, RetrievalRequest, SegmentResult
from backend.services.document_pipeline.pipeline import get_document_store
from backend.services.document_pipeline.segmentation import Segment
from backend.services.retrieval.es_search import search_es
from backend.services.reranker_service import rerank
from backend.services.weaviate_service import search_vectors
from backend.services.embedding_service import embed_text


PATH_LABELS = {
    "tag_summary_vector": ("summary", 1.15),
    "summary_hybrid": ("summary", 1.05),
    "text_hybrid": ("original_text", 1.0),
    "es_on_summary": ("summary", 1.05),
    "vector_on_summary": ("summary", 1.0),
    "es_on_text": ("original_text", 1.0),
    "vector_on_text": ("original_text", 1.0),
}


@dataclass
class Candidate:
    segment: Segment
    score: float = 0.0
    source_paths: list[str] = field(default_factory=list)
    rank_in_path: dict[str, int] = field(default_factory=dict)
    raw_scores: dict[str, float] = field(default_factory=dict)
    matched_tag_ids: list[int] = field(default_factory=list)


class MultiPathRetriever:
    def search_debug(self, request: RetrievalRequest) -> RetrievalDebugResponse:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return self.search_debug_local(request)
        return self.search_debug_local(request)

    async def search_debug_async(self, request: RetrievalRequest) -> RetrievalDebugResponse:
        from backend.services.retrieval.query_understanding import query_understanding_from_payload, understand_query
        from backend.services.retrieval.tag_path import search_tag_summary_path

        start = time.perf_counter()
        path_details: dict[str, PathResult] = {}
        raw_path_results: dict[str, list[Candidate]] = {}
        understanding_start = time.perf_counter()
        if request.query_understanding:
            understanding = query_understanding_from_payload(request.query, request.query_understanding)
        else:
            understanding = await understand_query(request.query, mode=request.query_understanding_mode)
        understanding_time_ms = elapsed_ms(understanding_start)
        query_vector: list[float] | None = None
        embedding_time_ms = 0
        vector_paths_enabled = any(
            path_name in {"tag_summary_vector", "summary_hybrid", "text_hybrid", "vector_on_summary", "vector_on_text"}
            for path_name in request.paths_enabled
        )
        if vector_paths_enabled:
            embedding_start = time.perf_counter()
            try:
                query_vector = await embed_text(understanding.rewritten_query or request.query)
            except Exception:
                query_vector = None
            embedding_time_ms = elapsed_ms(embedding_start)
        debug_trace: dict = {
            "query_understanding": {
                "source": understanding.source,
                "raw_json": understanding.raw_json,
                "rewritten_query": understanding.rewritten_query,
                "tag_ids": understanding.tag_ids,
                "must_terms": understanding.must_terms,
                "optional_terms": understanding.optional_terms,
                "validity_preference": understanding.validity_preference,
                "version_preference": understanding.version_preference,
                "error": understanding.error,
            },
            "paths": {},
            "merge": {},
            "rerank": {},
            "embedding": {"status": "ok" if query_vector else "unavailable"},
        }

        async def run_path(path_name: str) -> tuple[str, list[Candidate], PathResult, dict]:
            path_start = time.perf_counter()
            path_trace: dict = {}
            if path_name == "tag_summary_vector":
                results = await search_tag_summary_path(
                    request,
                    understanding,
                    top_k=max(request.top_k * 3, 15),
                    trace=path_trace,
                    query_vector=query_vector,
                )
            else:
                results = await self._search_path(
                    path_name,
                    request,
                    top_k=max(request.top_k * 3, 15),
                    trace=path_trace,
                    query_vector=query_vector,
                )
            result = PathResult(
                segments=[self._to_result(candidate) for candidate in results[: request.top_k]],
                count=len(results),
                time_ms=elapsed_ms(path_start),
            )
            path_trace.setdefault(path_name, {})
            path_trace[path_name].update(
                {
                    "returned_count": len(results),
                    "top_segment_ids": [candidate.segment.id for candidate in results[: request.top_k]],
                    "time_ms": elapsed_ms(path_start),
                }
            )
            return path_name, results, result, path_trace

        path_names = [path_name for path_name in request.paths_enabled if path_name in PATH_LABELS]
        path_search_start = time.perf_counter()
        path_results = await asyncio.gather(*(run_path(path_name) for path_name in path_names))
        path_search_time_ms = elapsed_ms(path_search_start)
        for path_name, results, result, path_trace in path_results:
            raw_path_results[path_name] = results
            path_details[path_name] = result
            debug_trace["paths"].update(path_trace)

        total_candidates = sum(len(items) for items in raw_path_results.values())
        merge_start = time.perf_counter()
        merged = self._merge(raw_path_results, request)
        merge_time_ms = elapsed_ms(merge_start)
        debug_trace["merge"] = {
            "input_by_path": {path: len(items) for path, items in raw_path_results.items()},
            "total_candidates": total_candidates,
            "unique_candidates": len(merged),
            "merged_top_segment_ids": [candidate.segment.id for candidate in merged[:20]],
        }
        rerank_start = time.perf_counter()
        final = await self._rerank_async(request.query, merged, trace=debug_trace["rerank"]) if request.rerank else merged
        rerank_time_ms = elapsed_ms(rerank_start) if request.rerank else 0
        final = final[: request.top_k]

        timing = {
            "total_time_ms": elapsed_ms(start),
            "query_understanding_time_ms": understanding_time_ms,
            "embedding_time_ms": embedding_time_ms,
            "path_search_time_ms": path_search_time_ms,
            "merge_time_ms": merge_time_ms,
            "rerank_time_ms": rerank_time_ms,
        }
        return RetrievalDebugResponse(
            query=request.query,
            final_segments=[self._to_result(candidate) for candidate in final],
            path_details=path_details,
            timing=timing,
            total_candidates=total_candidates,
            unique_candidates=len(merged),
            candidate_strategy=request.candidate_strategy,
            debug_trace=debug_trace,
        )

    def search_debug_local(self, request: RetrievalRequest) -> RetrievalDebugResponse:
        start = time.perf_counter()
        path_details: dict[str, PathResult] = {}
        raw_path_results: dict[str, list[Candidate]] = {}

        for path_name in request.paths_enabled:
            if path_name not in PATH_LABELS:
                continue
            path_start = time.perf_counter()
            results = self._search_path_local(path_name, request, top_k=max(request.top_k * 3, 15))
            raw_path_results[path_name] = results
            path_details[path_name] = PathResult(
                segments=[self._to_result(candidate) for candidate in results[: request.top_k]],
                count=len(results),
                time_ms=elapsed_ms(path_start),
            )

        total_candidates = sum(len(items) for items in raw_path_results.values())
        merge_start = time.perf_counter()
        merged = self._merge(raw_path_results, request)
        merge_time_ms = elapsed_ms(merge_start)
        rerank_start = time.perf_counter()
        final = self._rerank(request.query, merged) if request.rerank else merged
        rerank_time_ms = elapsed_ms(rerank_start) if request.rerank else 0
        final = final[: request.top_k]
        return RetrievalDebugResponse(
            query=request.query,
            final_segments=[self._to_result(candidate) for candidate in final],
            path_details=path_details,
            timing={
                "total_time_ms": elapsed_ms(start),
                "merge_time_ms": merge_time_ms,
                "rerank_time_ms": rerank_time_ms,
            },
            total_candidates=total_candidates,
            unique_candidates=len(merged),
            candidate_strategy=request.candidate_strategy,
            debug_trace={
                "mode": "local_sync_fallback",
                "paths": {path: {"returned_count": len(items)} for path, items in raw_path_results.items()},
            },
        )

    async def _search_path(
        self,
        path_name: str,
        request: RetrievalRequest,
        top_k: int,
        trace: dict | None = None,
        query_vector: list[float] | None = None,
    ) -> list[Candidate]:
        if trace is not None:
            trace.setdefault(path_name, {"requested_top_k": top_k, "steps": []})
        if path_name in {"es_on_summary", "es_on_text"}:
            try:
                results = await search_es(path_name, request.query, top_k)
                if trace is not None:
                    trace[path_name]["steps"].append(
                        {"name": "elasticsearch", "status": "ok", "raw_count": len(results)}
                    )
                filtered = [
                    candidate
                    for candidate in results
                    if include_by_validity(get_document_store().get_document(candidate.segment.document_id), request.validity_filter)
                ]
                if filtered:
                    if trace is not None:
                        trace[path_name]["steps"].append(
                            {"name": "validity_filter", "status": "ok", "filtered_count": len(filtered)}
                        )
                    return filtered
            except Exception as exc:
                if trace is not None:
                    trace[path_name]["steps"].append({"name": "elasticsearch", "status": "failed", "error": str(exc)})
        if path_name == "summary_hybrid":
            return await self._hybrid_path("summary_hybrid", "es_on_summary", "vector_on_summary", request, top_k, trace, query_vector)
        if path_name == "text_hybrid":
            return await self._hybrid_path("text_hybrid", "es_on_text", "vector_on_text", request, top_k, trace, query_vector)
        if path_name in {"vector_on_summary", "vector_on_text"}:
            try:
                results = await search_vectors(path_name, request.query, top_k, query_vector=query_vector)
                if trace is not None:
                    trace[path_name]["steps"].append({"name": "weaviate_vector", "status": "ok", "raw_count": len(results)})
                filtered = [
                    candidate
                    for candidate in results
                    if include_by_validity(get_document_store().get_document(candidate.segment.document_id), request.validity_filter)
                ]
                if filtered:
                    return filtered
            except Exception as exc:
                if trace is not None:
                    trace[path_name]["steps"].append({"name": "weaviate_vector", "status": "failed", "error": str(exc)})
        if trace is not None:
            trace[path_name]["steps"].append({"name": "local_fallback", "status": "used"})
        return self._search_path_local(path_name, request, top_k)

    async def _hybrid_path(
        self,
        path_name: str,
        es_path: str,
        vector_path: str,
        request: RetrievalRequest,
        top_k: int,
        trace: dict | None = None,
        query_vector: list[float] | None = None,
    ) -> list[Candidate]:
        if trace is not None:
            trace.setdefault(path_name, {"requested_top_k": top_k, "steps": []})
        results: dict[str, Candidate] = {}
        es_results, vector_results = await asyncio.gather(
            self._search_path(es_path, request, top_k, trace, query_vector),
            self._search_path(vector_path, request, top_k, trace, query_vector),
        )
        for source_path, items in ((es_path, es_results), (vector_path, vector_results)):
            if trace is not None:
                trace[path_name]["steps"].append(
                    {"name": source_path, "status": "collected", "count": len(items)}
                )
            for item in items:
                key = item.segment.stable_id or str(item.segment.id)
                existing = results.get(key)
                if existing is None:
                    existing = Candidate(segment=item.segment)
                    results[key] = existing
                existing.source_paths.append(path_name)
                existing.raw_scores[source_path] = item.raw_scores.get(source_path, item.score)
                if item.rank_in_path:
                    rank = min(item.rank_in_path.values())
                    existing.rank_in_path[path_name] = min(existing.rank_in_path.get(path_name, rank), rank)
                existing.score += 1 / (60 + min(item.rank_in_path.values() or [9999]))
        candidates = list(results.values())
        candidates.sort(key=lambda item: item.score, reverse=True)
        for rank, candidate in enumerate(candidates, start=1):
            candidate.rank_in_path[path_name] = rank
            candidate.raw_scores[path_name] = round(candidate.score, 4)
        if trace is not None:
            trace[path_name]["steps"].append(
                {"name": "rrf_merge", "status": "ok", "unique_count": len(candidates)}
            )
        return candidates[:top_k]

    def _search_path_local(self, path_name: str, request: RetrievalRequest, top_k: int) -> list[Candidate]:
        field, boost = PATH_LABELS[path_name]
        if path_name == "summary_hybrid":
            field = "summary"
        elif path_name == "text_hybrid":
            field = "original_text"
        elif path_name == "tag_summary_vector":
            field = "summary"
        query_terms = tokenize(request.query)
        store = get_document_store()
        results: list[Candidate] = []
        for segment in store.segments.values():
            doc = store.get_document(segment.document_id)
            if not doc or not include_by_validity(doc, request.validity_filter):
                continue
            parent = store.get_parent_segment(segment.parent_id)
            text = getattr(segment, field)
            parent_text = f"{parent.title or ''} {parent.summary or ''} {' '.join(parent.keywords or [])}" if parent else ""
            metadata_text = f"{doc.title or ''} {doc.regulation_number or ''} {parent_text} {' '.join(segment.keywords)}"
            score = score_text(query_terms, text, metadata_text, semantic=path_name.startswith("vector")) * boost
            if score <= 0:
                continue
            candidate = Candidate(segment=segment, score=score)
            candidate.source_paths.append(path_name)
            candidate.raw_scores[path_name] = round(score, 4)
            results.append(candidate)
        results.sort(key=lambda item: item.score, reverse=True)
        for rank, candidate in enumerate(results, start=1):
            candidate.rank_in_path[path_name] = rank
        return results[:top_k]

    def _merge(self, path_results: dict[str, list[Candidate]], request: RetrievalRequest) -> list[Candidate]:
        merged: dict[str, Candidate] = {}
        for path_name, results in path_results.items():
            for candidate in results:
                segment = candidate.segment
                key = segment.stable_id or segment.content_hash or str(segment.id)
                existing = merged.get(key)
                if existing is None:
                    existing = Candidate(segment=segment)
                    merged[key] = existing
                existing.source_paths.extend(candidate.source_paths or [path_name])
                existing.rank_in_path[path_name] = candidate.rank_in_path[path_name]
                existing.raw_scores[path_name] = candidate.raw_scores[path_name]
                existing.matched_tag_ids = sorted(set(existing.matched_tag_ids + candidate.matched_tag_ids))

        candidates = list(merged.values())
        candidates.sort(
            key=lambda item: (
                -len(set(item.source_paths)),
                min(item.rank_in_path.values()) if item.rank_in_path else 9999,
                item.segment.segment_index,
            )
        )
        return candidates[: request.max_candidates]

    async def _rerank_async(self, query: str, candidates: list[Candidate], trace: dict | None = None) -> list[Candidate]:
        documents = [self._rerank_text(candidate) for candidate in candidates]
        if trace is not None:
            trace.update(
                {
                    "candidate_count": len(candidates),
                    "input_preview": [
                        {"segment_id": candidate.segment.id, "text": documents[index][:500]}
                        for index, candidate in enumerate(candidates[:10])
                    ],
                    "status": "not_started",
                }
            )
        try:
            results = await rerank(query, documents, top_n=len(candidates))
            if trace is not None:
                trace["status"] = "qwen_rerank_ok"
                trace["raw_output_preview"] = results[:20]
            ranked: list[Candidate] = []
            for item in results:
                index = int(item.get("index", -1))
                if 0 <= index < len(candidates):
                    candidate = candidates[index]
                    candidate.score = float(item.get("relevance_score", item.get("score", candidate.score)))
                    ranked.append(candidate)
            if ranked:
                return ranked
        except Exception as exc:
            if trace is not None:
                trace["status"] = "fallback_local"
                trace["error"] = str(exc)
        return self._rerank(query, candidates)

    def _rerank_text(self, candidate: Candidate) -> str:
        segment = candidate.segment
        store = get_document_store()
        doc = store.get_document(segment.document_id)
        parent = store.get_parent_segment(segment.parent_id)
        tag_text = f"匹配标签ID：{','.join(str(tag_id) for tag_id in candidate.matched_tag_ids)}" if candidate.matched_tag_ids else ""
        return (
            f"标题：{doc.title if doc else ''}\n"
            f"文件：{doc.filename if doc else ''}\n"
            f"时效性：{doc.validity_status if doc else ''}\n"
            f"父段标题：{parent.title if parent else ''}\n"
            f"父段摘要：{parent.summary if parent else ''}\n"
            f"{tag_text}\n"
            f"摘要：{segment.summary}\n"
            f"原文：{segment.original_text[:1600]}"
        )

    def _rerank(self, query: str, candidates: list[Candidate]) -> list[Candidate]:
        terms = tokenize(query)
        for candidate in candidates:
            segment = candidate.segment
            store = get_document_store()
            doc = store.get_document(segment.document_id)
            parent = store.get_parent_segment(segment.parent_id)
            parent_text = f"{parent.title or ''} {parent.summary or ''} {' '.join(parent.keywords or [])}" if parent else ""
            combined = f"{doc.title if doc else ''} {parent_text} {' '.join(segment.keywords)} {segment.summary} {segment.original_text}"
            lexical = score_text(terms, combined, "", semantic=False)
            multipath_bonus = math.log1p(len(set(candidate.source_paths))) * 0.4
            parent_bonus = 0.25 if parent and any(path.startswith("parent_") for path in candidate.source_paths) else 0.0
            candidate.score = lexical + multipath_bonus
            candidate.score += parent_bonus
        candidates.sort(key=lambda item: item.score, reverse=True)
        return candidates

    def _to_result(self, candidate: Candidate) -> SegmentResult:
        segment = candidate.segment
        store = get_document_store()
        doc = store.get_document(segment.document_id)
        parent = store.get_parent_segment(segment.parent_id)
        return SegmentResult(
            segment_id=segment.id,
            document_id=segment.document_id,
            parent_id=segment.parent_id,
            parent_title=parent.title if parent else None,
            parent_summary=parent.summary if parent else None,
            filename=doc.filename if doc else "",
            title=doc.title if doc else None,
            original_text=segment.original_text,
            summary=segment.summary,
            keywords=segment.keywords,
            score=round(candidate.score, 4),
            source_paths=sorted(set(candidate.source_paths)),
            rank_in_path=candidate.rank_in_path,
            raw_scores=candidate.raw_scores,
            matched_tag_ids=candidate.matched_tag_ids,
            section_path=segment.section_path,
            article_no=segment.article_no,
            validity_status=doc.validity_status if doc else "未知",
        )


def tokenize(query: str) -> list[str]:
    tokens = re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z0-9]{2,}", query)
    if not tokens and query.strip():
        tokens = [query.strip()]
    return tokens


def score_text(query_terms: list[str], text: str, metadata_text: str, semantic: bool) -> float:
    haystack = f"{metadata_text} {text}".lower()
    score = 0.0
    for term in query_terms:
        lowered = term.lower()
        count = haystack.count(lowered)
        if count:
            score += 1.0 + math.log1p(count)
        elif semantic and fuzzy_overlap(lowered, haystack):
            score += 0.35
    return score


def fuzzy_overlap(term: str, text: str) -> bool:
    chars = [char for char in term if "\u4e00" <= char <= "\u9fff"]
    if len(chars) < 2:
        return False
    hits = sum(1 for char in chars if char in text)
    return hits / len(chars) >= 0.7


def include_by_validity(doc, validity_filter: str | None) -> bool:
    status = doc.validity_status or "未知"
    historical = status in {"已废止", "失效"} or "废止" in status or "失效" in status
    if validity_filter in (None, "", "现行有效"):
        return not historical
    if validity_filter == "历史版本":
        return historical or any(mark in doc.filename for mark in ("修正", "修改", "修订"))
    if validity_filter == "全部":
        return True
    return validity_filter in status


def elapsed_ms(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)


retriever = MultiPathRetriever()
