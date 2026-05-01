import time

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select

from backend.config import get_settings
from backend.db.session import AsyncSessionLocal
from backend.models.document import DocumentModel
from backend.models.ingestion_run import IngestionRunModel
from backend.models.segment import ParentSegmentModel, SegmentModel
from backend.models.tag import ParentSegmentTagModel, SegmentTagModel, TagModel
from backend.services.document_pipeline.pipeline import get_document_store
from backend.services.retrieval.logs import list_retrieval_logs
from backend.services.system_settings import all_model_options, get_system_settings, update_model_enabled, update_system_settings
from backend.services.weaviate_service import SUMMARY_CLASS, TEXT_CLASS


router = APIRouter()


class SystemSettingsUpdate(BaseModel):
    intent_model_id: str | None = None
    tool_model_id: str | None = None
    answer_model_id: str | None = None


class ModelEnabledUpdate(BaseModel):
    enabled: bool


@router.get("/health")
async def health():
    return {"status": "ok", "service": get_settings().app_name}


@router.get("/stats")
async def stats():
    store = get_document_store()
    return {
        "documents": len(store.documents),
        "parent_segments": len(store.parent_segments),
        "segments": len(store.segments),
        "pipeline_status": store.pipeline_status["status"],
        "source_dir": str(get_settings().source_dir_path),
    }


@router.get("/settings")
async def settings():
    return {
        **get_system_settings(),
        "models": all_model_options(),
    }


@router.patch("/settings")
async def update_settings(payload: SystemSettingsUpdate):
    try:
        updated = update_system_settings(payload.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        **updated,
        "models": all_model_options(),
    }


@router.patch("/models/{model_id:path}")
async def update_model(model_id: str, payload: ModelEnabledUpdate):
    try:
        model = update_model_enabled(model_id, payload.enabled)
        settings = get_system_settings()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "model": model,
        **settings,
        "models": all_model_options(),
    }


@router.get("/monitor")
async def monitor():
    settings = get_settings()
    store = get_document_store()
    started = time.perf_counter()
    database = await database_status()
    elasticsearch = await elasticsearch_status()
    weaviate = await weaviate_status()
    return {
        "service": {
            "status": "ok",
            "name": settings.app_name,
            "env": settings.app_env,
            "source_dir": str(settings.source_dir_path),
            "source_exists": settings.source_dir_path.exists(),
            "llm_model": settings.llm_model,
            "embedding_model": settings.embedding_model,
            "reranker_model": settings.reranker_model,
        },
        "store": {
            "documents": len(store.documents),
            "parent_segments": len(store.parent_segments),
            "segments": len(store.segments),
            "pipeline_status": store.pipeline_status,
        },
        "database": database,
        "elasticsearch": elasticsearch,
        "weaviate": weaviate,
        "retrieval": list_retrieval_logs(limit=10),
        "generated_at": int(time.time()),
        "time_ms": int((time.perf_counter() - started) * 1000),
    }


async def database_status() -> dict:
    try:
        async with AsyncSessionLocal() as session:
            counts = {
                "documents": await scalar_count(session, DocumentModel),
                "parent_segments": await scalar_count(session, ParentSegmentModel),
                "segments": await scalar_count(session, SegmentModel),
                "tags": await scalar_count(session, TagModel),
                "parent_segment_tags": await scalar_count(session, ParentSegmentTagModel),
                "segment_tags": await scalar_count(session, SegmentTagModel),
                "ingestion_runs": await scalar_count(session, IngestionRunModel),
            }
            result = await session.execute(
                select(IngestionRunModel)
                .order_by(IngestionRunModel.created_at.desc(), IngestionRunModel.id.desc())
                .limit(10)
            )
            recent_runs = [
                {
                    "id": row.id,
                    "relative_path": row.relative_path,
                    "filename": row.filename,
                    "status": row.status,
                    "model": row.model,
                    "duration_ms": row.duration_ms,
                    "segment_count": row.segment_count,
                    "error_message": row.error_message,
                    "created_at": row.created_at.isoformat() if row.created_at else None,
                }
                for row in result.scalars().all()
            ]
        return {"enabled": True, "status": "ok", "counts": counts, "recent_ingestion_runs": recent_runs}
    except Exception as exc:
        return {"enabled": True, "status": "failed", "error": str(exc)}


async def scalar_count(session, model) -> int:
    return int((await session.execute(select(func.count()).select_from(model))).scalar_one())


async def elasticsearch_status() -> dict:
    settings = get_settings()
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            health = await client.get(f"{settings.elasticsearch_url}/_cluster/health")
            health.raise_for_status()
            count = await client.get(f"{settings.elasticsearch_url}/{settings.elasticsearch_index}/_count")
            doc_count = 0 if count.status_code == 404 else int(count.json().get("count", 0))
        return {
            "status": "ok",
            "url": settings.elasticsearch_url,
            "index": settings.elasticsearch_index,
            "cluster_status": health.json().get("status"),
            "document_count": doc_count,
        }
    except Exception as exc:
        return {
            "status": "failed",
            "url": settings.elasticsearch_url,
            "index": settings.elasticsearch_index,
            "error": str(exc),
        }


async def weaviate_status() -> dict:
    settings = get_settings()
    classes = {}
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            meta = await client.get(f"{settings.weaviate_url}/v1/meta")
            meta.raise_for_status()
            for class_name in (SUMMARY_CLASS, TEXT_CLASS):
                schema = await client.get(f"{settings.weaviate_url}/v1/schema/{class_name}")
                exists = schema.status_code == 200
                count = await weaviate_class_count(client, settings.weaviate_url, class_name) if exists else 0
                classes[class_name] = {"exists": exists, "count": count}
        return {"status": "ok", "url": settings.weaviate_url, "classes": classes}
    except Exception as exc:
        return {"status": "failed", "url": settings.weaviate_url, "classes": classes, "error": str(exc)}


async def weaviate_class_count(client: httpx.AsyncClient, base_url: str, class_name: str) -> int:
    response = await client.post(
        f"{base_url}/v1/graphql",
        json={"query": f"{{ Aggregate {{ {class_name} {{ meta {{ count }} }} }} }}"},
    )
    if response.status_code >= 400:
        return 0
    rows = response.json().get("data", {}).get("Aggregate", {}).get(class_name, [])
    return int(rows[0].get("meta", {}).get("count", 0)) if rows else 0
