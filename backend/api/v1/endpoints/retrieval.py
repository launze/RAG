from fastapi import APIRouter, HTTPException, Query

from backend.schemas.retrieval import DEFAULT_PATHS, RetrievalDebugResponse, RetrievalRequest, SegmentResult
from backend.services.app_logs import record_app_log
from backend.services.document_pipeline.pipeline import get_document_store
from backend.services.retrieval.es_search import index_store
from backend.services.retrieval.logs import list_retrieval_logs, record_retrieval_log
from backend.services.retrieval.multi_path import Candidate, retriever
from backend.services.weaviate_service import index_store_vectors


router = APIRouter()


@router.post("/search-debug", response_model=RetrievalDebugResponse)
async def search_debug(request: RetrievalRequest):
    try:
        response = await retriever.search_debug_async(request)
    except Exception as exc:
        await record_app_log(
            module="retrieval",
            action="retrieval_debug",
            level="error",
            status="failed",
            title=f"检索调试失败：{request.query[:80]}",
            message=str(exc),
            query=request.query,
            meta={"error_type": exc.__class__.__name__, "request": request.model_dump()},
        )
        raise
    record_retrieval_log(response)
    await record_app_log(
        module="retrieval",
        action="retrieval_debug",
        status="completed",
        title=f"检索调试：{request.query[:80]}",
        message=build_retrieval_summary(response),
        query=request.query,
        duration_ms=response.timing.get("total_time_ms"),
        meta={
            "top_k": request.top_k,
            "max_candidates": request.max_candidates,
            "query_understanding_mode": request.query_understanding_mode,
            "validity_filter": request.validity_filter,
            "total_candidates": response.total_candidates,
            "unique_candidates": response.unique_candidates,
            "final_segment_ids": [item.segment_id for item in response.final_segments],
            "timing": response.timing,
        },
    )
    return response


@router.post("/search", response_model=list[SegmentResult])
async def search(request: RetrievalRequest):
    response = await retriever.search_debug_async(request)
    await record_app_log(
        module="retrieval",
        action="retrieval_search",
        status="completed",
        title=f"检索查询：{request.query[:80]}",
        message=build_retrieval_summary(response),
        query=request.query,
        duration_ms=response.timing.get("total_time_ms"),
        meta={
            "total_candidates": response.total_candidates,
            "unique_candidates": response.unique_candidates,
            "final_segment_ids": [item.segment_id for item in response.final_segments],
            "timing": response.timing,
        },
    )
    return response.final_segments


@router.post("/single-path", response_model=RetrievalDebugResponse)
async def single_path(request: RetrievalRequest, path: str):
    if path not in DEFAULT_PATHS:
        raise HTTPException(status_code=400, detail="Unknown retrieval path")
    request.paths_enabled = [path]
    return await retriever.search_debug_async(request)


@router.get("/segments/{segment_id}", response_model=SegmentResult)
async def get_segment(segment_id: int):
    segment = get_document_store().segments.get(segment_id)
    if not segment:
        raise HTTPException(status_code=404, detail="Segment not found")
    return retriever._to_result(Candidate(segment=segment, score=1.0))


@router.get("/logs")
async def logs(limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0)):
    return list_retrieval_logs(limit=limit, offset=offset)


@router.post("/reindex")
async def reindex():
    return await index_store(get_document_store())


@router.post("/reindex-vectors")
async def reindex_vectors():
    try:
        return await index_store_vectors(get_document_store())
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


def build_retrieval_summary(response: RetrievalDebugResponse) -> str:
    titles = []
    for item in response.final_segments[:3]:
        title = item.title or item.filename
        if title and title not in titles:
            titles.append(title)
    parts = [
        f"候选 {response.total_candidates} 条",
        f"去重 {response.unique_candidates} 条",
        f"最终 {len(response.final_segments)} 条",
        f"耗时 {response.timing.get('total_time_ms', 0)}ms",
    ]
    if titles:
        parts.append(f"命中文档：{'；'.join(titles)}")
    return "，".join(parts)
