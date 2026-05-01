import hashlib
import re
import time

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from pathlib import Path
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from backend.schemas.document import DocumentDetail, DocumentOut, SegmentOut
from backend.config import get_settings
from backend.db.session import AsyncSessionLocal
from backend.models.document import DocumentModel
from backend.models.ingestion_run import IngestionRunModel
from backend.services.document_pipeline.llm_ingestion import ingest_directory_with_llm
from backend.services.document_pipeline.persistence import load_store_from_database, sync_store_to_database
from backend.services.document_pipeline.pipeline import get_document_store
from backend.models.segment import ParentSegmentModel, SegmentModel
from backend.models.tag import ParentSegmentTagModel, SegmentTagModel
from backend.services.app_logs import record_app_log
from backend.services.retrieval.es_search import clear_index, index_store
from backend.services.weaviate_service import clear_vector_classes
from backend.utils.text_processing import normalize_text
from backend.utils.upload_parsing import SUPPORTED_UPLOAD_SUFFIXES, parse_uploaded_document


router = APIRouter()


class SelectedIngestRequest(BaseModel):
    relative_paths: list[str] = Field(default_factory=list)


@router.get("/", response_model=list[DocumentOut])
async def list_documents(limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0)):
    return [document_to_out(doc) for doc in get_document_store().list_documents(limit=limit, offset=offset)]


@router.get("/source-files")
async def list_source_files(
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ingestion_status: str | None = Query(default=None),
):
    root = get_settings().source_dir_path
    files = await filtered_source_files(root, ingestion_status=ingestion_status)
    page_files = files[offset : offset + limit]
    latest_runs = await latest_ingestion_runs([str(path.relative_to(root)) for path in page_files])
    items = []
    for path in page_files:
        stat = path.stat()
        relative_path = str(path.relative_to(root))
        run = latest_runs.get(relative_path)
        items.append(
            {
                "relative_path": relative_path,
                "filename": path.name,
                "size": stat.st_size,
                "modified_at": stat.st_mtime,
                "ingestion": run,
            }
        )
    return {"items": items, "total": len(files), "limit": limit, "offset": offset}


@router.get("/source-files/paths")
async def list_source_file_paths(ingestion_status: str | None = Query(default=None)):
    root = get_settings().source_dir_path
    files = await filtered_source_files(root, ingestion_status=ingestion_status)
    return {"relative_paths": [str(path.relative_to(root)) for path in files], "total": len(files)}


@router.get("/source-files/ingestion-run")
async def source_file_ingestion_run(relative_path: str):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(IngestionRunModel)
            .where(IngestionRunModel.relative_path == relative_path)
            .order_by(IngestionRunModel.created_at.desc(), IngestionRunModel.id.desc())
            .limit(1)
        )
        run = result.scalar_one_or_none()
    if not run:
        return {"relative_path": relative_path, "run": None}
    return {"relative_path": relative_path, "run": ingestion_run_to_dict(run, include_trace=True)}


@router.get("/stats")
async def document_stats():
    async with AsyncSessionLocal() as session:
        total = await session.scalar(select(func.count(DocumentModel.id)))
        completed = await session.scalar(select(func.count(DocumentModel.id)).where(DocumentModel.status == "completed"))
        parent_segments = await session.scalar(select(func.count(ParentSegmentModel.id)))
        segments = await session.scalar(select(func.count(SegmentModel.id)))
    return {
        "total": int(total or 0),
        "completed": int(completed or 0),
        "parent_segments": int(parent_segments or 0),
        "segments": int(segments or 0),
    }


@router.post("/upload", response_model=DocumentOut)
async def upload_document(file: UploadFile = File(...)):
    suffix = file.filename.rsplit(".", 1)[-1].lower() if file.filename and "." in file.filename else ""
    if suffix not in {"md", "txt"}:
        raise HTTPException(status_code=400, detail="Only .md and .txt files are supported")
    raw = await file.read()
    text = decode_upload(raw)
    settings = get_settings()
    doc = get_document_store().add_text(file.filename, text, settings.source_dir_path / "_uploads", settings.segment_target_chars)
    if not doc:
        raise HTTPException(status_code=400, detail="Uploaded file has no readable text")
    return document_to_out(doc)


@router.post("/upload-ingest")
async def upload_and_ingest(
    file: UploadFile = File(...),
    index_vectors: bool = Query(default=True),
    model_id: str | None = Query(default=None),
    llm_concurrency: int = Query(default=1, ge=1, le=20),
):
    started = time.perf_counter()
    settings = get_settings()
    filename = file.filename or "uploaded.txt"
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_UPLOAD_SUFFIXES:
        raise HTTPException(status_code=400, detail="Only .md, .txt, .docx and .xlsx files are supported")
    raw = await file.read()
    try:
        text, target_suffix = parse_uploaded_document(filename, raw)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not text.strip():
        raise HTTPException(status_code=400, detail="Uploaded file has no readable text")

    upload_dir = settings.source_dir_path / "_uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    saved_name = uploaded_text_filename(filename, text, target_suffix)
    saved_path = upload_dir / saved_name
    saved_path.write_text(text, encoding="utf-8")

    async with AsyncSessionLocal() as session:
        result = await ingest_directory_with_llm(
            session=session,
            store=get_document_store(),
            root=settings.source_dir_path,
            max_files=None,
            force=False,
            index_vectors=index_vectors,
            paths=[saved_path],
            model_id=model_id,
            llm_concurrency=llm_concurrency,
        )
    await record_document_log(
        action="document_upload_ingest",
        title=f"上传并入库：{filename}",
        result=result,
        started=started,
        target=saved_name,
        meta={"filename": filename, "saved_name": saved_name, "model_id": model_id, "llm_concurrency": llm_concurrency},
    )
    return result


@router.post("/batch-upload", response_model=list[DocumentOut])
async def batch_upload(files: list[UploadFile] = File(...)):
    results = []
    for file in files:
        raw = await file.read()
        settings = get_settings()
        doc = get_document_store().add_text(
            file.filename,
            decode_upload(raw),
            settings.source_dir_path / "_uploads",
            settings.segment_target_chars,
        )
        if doc:
            results.append(document_to_out(doc))
    return results


@router.post("/batch-process")
async def batch_process(
    max_files: int | None = Query(default=None, ge=1),
    force: bool = Query(default=True),
    persist: bool = Query(default=True),
):
    started = time.perf_counter()
    settings = get_settings()
    get_document_store().load_from_directory(settings.source_dir_path, max_files=max_files, force=force)
    if persist:
        async with AsyncSessionLocal() as session:
            get_document_store().pipeline_status["database"] = await sync_store_to_database(session, get_document_store())
    try:
        get_document_store().pipeline_status["elasticsearch"] = await index_store(get_document_store())
    except Exception as exc:
        get_document_store().pipeline_status["elasticsearch"] = {"status": "failed", "error": str(exc)}
    result = get_document_store().pipeline_status
    await record_document_log(
        action="document_batch_process",
        title="批处理分段",
        result=result,
        started=started,
        meta={"max_files": max_files, "force": force, "persist": persist},
    )
    return result


@router.get("/pipeline-status")
async def pipeline_status():
    return get_document_store().pipeline_status


@router.post("/sync-database")
async def sync_database():
    started = time.perf_counter()
    async with AsyncSessionLocal() as session:
        result = await sync_store_to_database(session, get_document_store())
    await record_app_log(
        module="documents",
        action="document_sync_database",
        status="completed",
        title="同步文档数据到数据库",
        message=f"文档 {result.get('documents', 0)} 个，父段 {result.get('parent_segments', 0)} 个，片段 {result.get('segments', 0)} 个",
        duration_ms=int((time.perf_counter() - started) * 1000),
        meta=result,
    )
    return result


@router.post("/load-database")
async def load_database():
    started = time.perf_counter()
    async with AsyncSessionLocal() as session:
        result = await load_store_from_database(session, get_document_store())
    await record_app_log(
        module="documents",
        action="document_load_database",
        status="completed",
        title="从数据库加载文档数据",
        message=f"文档 {result.get('documents', 0)} 个，父段 {result.get('parent_segments', 0)} 个，片段 {result.get('segments', 0)} 个",
        duration_ms=int((time.perf_counter() - started) * 1000),
        meta=result,
    )
    return result


@router.post("/llm-ingest")
async def llm_ingest(
    max_files: int | None = Query(default=5, ge=1, le=5000),
    force: bool = Query(default=False),
    index_vectors: bool = Query(default=True),
    only_pending: bool = Query(default=False),
    model_id: str | None = Query(default=None),
    llm_concurrency: int = Query(default=1, ge=1, le=20),
):
    started = time.perf_counter()
    settings = get_settings()
    try:
        paths = await pending_source_files(settings.source_dir_path, max_files=max_files) if only_pending else None
        async with AsyncSessionLocal() as session:
            result = await ingest_directory_with_llm(
                session=session,
                store=get_document_store(),
                root=settings.source_dir_path,
                max_files=max_files if not only_pending else None,
                force=force,
                index_vectors=index_vectors,
                paths=paths,
                model_id=model_id,
                llm_concurrency=llm_concurrency,
            )
        await record_document_log(
            action="document_batch_ingest",
            title="批量入库",
            result=result,
            started=started,
            meta={
                "max_files": max_files,
                "force": force,
                "only_pending": only_pending,
                "model_id": model_id,
                "llm_concurrency": llm_concurrency,
            },
        )
        return result
    except Exception as exc:
        result = mark_pipeline_failed("llm_ingest", exc)
        await record_document_log(action="document_batch_ingest", title="批量入库失败", result=result, started=started)
        return result


@router.post("/llm-ingest-file")
async def llm_ingest_file(
    relative_path: str,
    index_vectors: bool = Query(default=True),
    model_id: str | None = Query(default=None),
    llm_concurrency: int = Query(default=1, ge=1, le=20),
):
    started = time.perf_counter()
    settings = get_settings()
    try:
        path = resolve_source_file(relative_path)
        async with AsyncSessionLocal() as session:
            result = await ingest_directory_with_llm(
                session=session,
                store=get_document_store(),
                root=settings.source_dir_path,
                max_files=None,
                force=False,
                index_vectors=index_vectors,
                paths=[path],
                model_id=model_id,
                llm_concurrency=llm_concurrency,
            )
        await record_document_log(
            action="document_file_ingest",
            title=f"单文件入库：{relative_path}",
            result=result,
            started=started,
            target=relative_path,
            meta={"model_id": model_id, "llm_concurrency": llm_concurrency},
        )
        return result
    except HTTPException:
        raise
    except Exception as exc:
        result = mark_pipeline_failed("llm_ingest_file", exc, current_file=relative_path)
        await record_document_log(
            action="document_file_ingest",
            title=f"单文件入库失败：{relative_path}",
            result=result,
            started=started,
            target=relative_path,
        )
        return result


@router.post("/llm-ingest-selected")
async def llm_ingest_selected(
    request: SelectedIngestRequest,
    index_vectors: bool = Query(default=True),
    model_id: str | None = Query(default=None),
    llm_concurrency: int = Query(default=1, ge=1, le=20),
):
    started = time.perf_counter()
    settings = get_settings()
    if not request.relative_paths:
        raise HTTPException(status_code=400, detail="No source files selected")
    seen: set[str] = set()
    try:
        paths = []
        for relative_path in request.relative_paths:
            if relative_path in seen:
                continue
            seen.add(relative_path)
            paths.append(resolve_source_file(relative_path))
        async with AsyncSessionLocal() as session:
            result = await ingest_directory_with_llm(
                session=session,
                store=get_document_store(),
                root=settings.source_dir_path,
                max_files=None,
                force=False,
                index_vectors=index_vectors,
                paths=paths,
                model_id=model_id,
                llm_concurrency=llm_concurrency,
            )
        await record_document_log(
            action="document_batch_ingest",
            title=f"批量入库选中文件：{len(paths)} 个",
            result=result,
            started=started,
            meta={
                "selected_count": len(paths),
                "relative_paths": request.relative_paths[:200],
                "model_id": model_id,
                "llm_concurrency": llm_concurrency,
            },
        )
        return result
    except HTTPException:
        raise
    except Exception as exc:
        result = mark_pipeline_failed("llm_ingest_selected", exc)
        await record_document_log(
            action="document_batch_ingest",
            title="批量入库选中文件失败",
            result=result,
            started=started,
            meta={"selected_count": len(request.relative_paths), "relative_paths": request.relative_paths[:200]},
        )
        return result


@router.post("/clear-ingested-data")
async def clear_ingested_data():
    started = time.perf_counter()
    async with AsyncSessionLocal() as session:
        await session.execute(delete(ParentSegmentTagModel))
        await session.execute(delete(SegmentTagModel))
        await session.execute(delete(SegmentModel))
        await session.execute(delete(ParentSegmentModel))
        await session.execute(delete(IngestionRunModel))
        await session.commit()
        await load_store_from_database(session, get_document_store())
    es_result = await clear_index()
    vector_result = await clear_vector_classes()
    get_document_store().pipeline_status = {
        "status": "cleared",
        "stage": "cleared",
        "documents": len(get_document_store().documents),
        "parent_segments": len(get_document_store().parent_segments),
        "segments": len(get_document_store().segments),
        "elasticsearch": es_result,
        "weaviate": vector_result,
        "debug_trace": {"operation": "clear_ingested_data"},
    }
    result = get_document_store().pipeline_status
    await record_document_log(action="document_clear", title="清空入库数据", result=result, started=started)
    return result


@router.post("/initialize-source-files")
async def initialize_source_files():
    started = time.perf_counter()
    settings = get_settings()
    async with AsyncSessionLocal() as session:
        await session.execute(delete(ParentSegmentTagModel))
        await session.execute(delete(SegmentTagModel))
        await session.execute(delete(SegmentModel))
        await session.execute(delete(ParentSegmentModel))
        await session.execute(delete(IngestionRunModel))
        await session.execute(delete(DocumentModel))
        await session.commit()

    store = get_document_store()
    store.reset()
    source_files = sorted([p for p in settings.source_dir_path.rglob("*") if p.suffix.lower() in {".md", ".txt"}])
    es_result = await clear_index()
    vector_result = await clear_vector_classes()
    store.pipeline_status = {
        "status": "initialized",
        "stage": "waiting_for_ingestion",
        "total_files": len(source_files),
        "processed_files": 0,
        "documents": 0,
        "parent_segments": 0,
        "segments": 0,
        "errors": [],
        "started_at": None,
        "finished_at": time.time(),
        "current_file": None,
        "current_operation": "已重新读取目录文件，等待选择入库",
        "elasticsearch": es_result,
        "weaviate": vector_result,
        "debug_trace": {
            "operation": "initialize_source_files",
            "source_dir": str(settings.source_dir_path),
            "source_files": len(source_files),
        },
    }
    await record_document_log(
        action="document_initialize",
        title="初始化源文件目录",
        result=store.pipeline_status,
        started=started,
        meta={"source_dir": str(settings.source_dir_path), "total_files": len(source_files)},
    )
    return store.pipeline_status


@router.get("/{document_id}", response_model=DocumentDetail)
async def get_document(document_id: int):
    store = get_document_store()
    doc = store.get_document(document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    segments = [segment_to_out(segment) for segment in store.get_segments_for_document(document_id)]
    return DocumentDetail(**document_to_out(doc).model_dump(), segments=segments)


@router.delete("/{document_id}")
async def delete_document(document_id: int):
    deleted = get_document_store().delete_document(document_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Document not found")
    return {"status": "deleted", "document_id": document_id}


@router.post("/{document_id}/reprocess", response_model=DocumentOut)
async def reprocess_document(document_id: int):
    settings = get_settings()
    doc = get_document_store().reprocess_document(document_id, settings.source_dir_path, settings.segment_target_chars)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found or source file is missing")
    return document_to_out(doc)


def decode_upload(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return normalize_text(raw.decode(encoding))
        except UnicodeDecodeError:
            continue
    return normalize_text(raw.decode("utf-8", errors="ignore"))


def uploaded_text_filename(filename: str, text: str, suffix: str) -> str:
    stem = re.sub(r"[^\w\u4e00-\u9fff.-]+", "_", Path(filename).stem).strip("._") or "uploaded"
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    return f"{digest}_{stem}{suffix}"


def resolve_source_file(relative_path: str) -> Path:
    root = get_settings().source_dir_path.resolve()
    path = (root / relative_path).resolve()
    try:
        path.relative_to(root)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Source file not found") from exc
    if path.suffix.lower() not in {".md", ".txt"} or not path.exists():
        raise HTTPException(status_code=404, detail="Source file not found")
    return path


async def latest_ingestion_runs(relative_paths: list[str]) -> dict[str, dict]:
    if not relative_paths:
        return {}
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(IngestionRunModel)
            .where(IngestionRunModel.relative_path.in_(relative_paths))
            .order_by(IngestionRunModel.relative_path, IngestionRunModel.created_at.desc(), IngestionRunModel.id.desc())
        )
        rows = result.scalars().all()
    latest: dict[str, dict] = {}
    for row in rows:
        if row.relative_path not in latest:
            latest[row.relative_path] = ingestion_run_to_dict(row, include_trace=False)
    return latest


async def pending_source_files(root: Path, max_files: int | None = None) -> list[Path]:
    pending = await filtered_source_files(root, ingestion_status="pending")
    return pending[:max_files] if max_files else pending


async def filtered_source_files(root: Path, ingestion_status: str | None = None) -> list[Path]:
    files = sorted([p for p in root.rglob("*") if p.suffix.lower() in {".md", ".txt"}])
    if not ingestion_status or ingestion_status == "all":
        return files
    relative_paths = [str(path.relative_to(root)) for path in files]
    latest_runs = await latest_ingestion_runs(relative_paths)

    def matches(path: Path) -> bool:
        status = latest_runs.get(str(path.relative_to(root)), {}).get("status")
        if ingestion_status == "pending":
            return status != "completed"
        return status == ingestion_status

    return [path for path in files if matches(path)]


def ingestion_run_to_dict(run: IngestionRunModel, include_trace: bool) -> dict:
    data = {
        "id": run.id,
        "relative_path": run.relative_path,
        "filename": run.filename,
        "status": run.status,
        "model": run.model,
        "duration_ms": run.duration_ms,
        "segment_count": run.segment_count,
        "error_message": run.error_message,
        "created_at": run.created_at.isoformat() if run.created_at else None,
    }
    if include_trace:
        data["trace"] = run.trace
    return data


def mark_pipeline_failed(operation: str, exc: Exception, current_file: str | None = None) -> dict:
    store = get_document_store()
    error = str(exc).strip() or repr(exc)
    store.pipeline_status = {
        **store.pipeline_status,
        "status": "failed",
        "stage": operation,
        "current_operation": "入库流程失败",
        "current_file": current_file,
        "finished_at": time.time(),
        "errors": [
            *store.pipeline_status.get("errors", []),
            {
                "type": exc.__class__.__name__,
                "message": error,
                "repr": repr(exc),
            },
        ],
        "debug_trace": {
            **store.pipeline_status.get("debug_trace", {}),
            "failed_operation": operation,
            "error_type": exc.__class__.__name__,
            "error": error,
        },
    }
    return store.pipeline_status


async def record_document_log(
    *,
    action: str,
    title: str,
    result: dict,
    started: float,
    target: str | None = None,
    meta: dict | None = None,
) -> None:
    status = result.get("status") or result.get("stage") or "completed"
    errors = result.get("errors") or []
    latest_error = errors[-1] if errors else {}
    message = document_log_message(result)
    await record_app_log(
        module="documents",
        action=action,
        level="error" if status == "failed" else "warning" if status == "completed_with_errors" else "info",
        status=status,
        title=title,
        message=latest_error.get("message") or latest_error.get("error") or message,
        target=target or result.get("current_file"),
        duration_ms=int((time.perf_counter() - started) * 1000),
        meta={
            **(meta or {}),
            "status": status,
            "stage": result.get("stage"),
            "total_files": result.get("total_files"),
            "processed_files": result.get("processed_files"),
            "documents": result.get("documents"),
            "parent_segments": result.get("parent_segments"),
            "segments": result.get("segments"),
            "current_file": result.get("current_file"),
            "errors": errors[:20],
            "debug_trace": result.get("debug_trace"),
        },
    )


def document_log_message(result: dict) -> str:
    parts = []
    if result.get("total_files") is not None:
        parts.append(f"文件 {result.get('processed_files', 0)}/{result.get('total_files', 0)}")
    if result.get("documents") is not None:
        parts.append(f"文档 {result.get('documents', 0)} 个")
    if result.get("parent_segments") is not None:
        parts.append(f"父段 {result.get('parent_segments', 0)} 个")
    if result.get("segments") is not None:
        parts.append(f"片段 {result.get('segments', 0)} 个")
    if result.get("current_file"):
        parts.append(f"当前文件 {result.get('current_file')}")
    if result.get("errors"):
        parts.append(f"错误 {len(result.get('errors') or [])} 个")
    return "，".join(parts) or result.get("current_operation") or result.get("stage") or "操作完成"


def document_to_out(doc) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        filename=doc.filename,
        relative_path=doc.relative_path,
        source_batch=doc.source_batch,
        file_hash=doc.file_hash,
        title=doc.title,
        issuing_authority=doc.issuing_authority,
        regulation_number=doc.regulation_number,
        publish_date=doc.publish_date,
        effective_date=doc.effective_date,
        validity_status=doc.validity_status,
        effect_level=doc.effect_level,
        total_segments=doc.total_segments,
        status=doc.status,
    )


def segment_to_out(segment) -> SegmentOut:
    return SegmentOut(
        id=segment.id,
        stable_id=segment.stable_id,
        document_id=segment.document_id,
        parent_id=segment.parent_id,
        segment_index=segment.segment_index,
        section_path=segment.section_path,
        article_no=segment.article_no,
        original_text=segment.original_text,
        summary=segment.summary,
        keywords=segment.keywords,
        char_count=segment.char_count,
    )
