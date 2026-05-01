from datetime import datetime

from sqlalchemy import func, or_, select

from backend.db.session import AsyncSessionLocal
from backend.models.app_log import AppLogModel


MODULE_LABELS = {
    "chat": "问答智能体",
    "retrieval": "检索调试",
    "documents": "文档管理",
}

ACTION_LABELS = {
    "chat_completion": "问答请求",
    "chat_stream": "问答流式调试",
    "retrieval_debug": "检索调试",
    "retrieval_search": "检索查询",
    "document_upload_ingest": "上传并入库",
    "document_batch_ingest": "批量入库",
    "document_file_ingest": "单文件入库",
    "document_initialize": "初始化目录",
    "document_clear": "清空入库数据",
    "document_batch_process": "批处理分段",
    "document_sync_database": "同步数据库",
    "document_load_database": "加载数据库",
}

STATUS_LABELS = {
    "completed": "成功",
    "completed_with_errors": "部分完成",
    "failed": "失败",
    "running": "处理中",
    "initialized": "已初始化",
    "cleared": "已清空",
    "ok": "成功",
}


async def record_app_log(
    *,
    module: str,
    action: str,
    title: str,
    level: str = "info",
    status: str | None = None,
    message: str | None = None,
    query: str | None = None,
    target: str | None = None,
    duration_ms: int | None = None,
    meta: dict | None = None,
) -> None:
    try:
        async with AsyncSessionLocal() as session:
            session.add(
                AppLogModel(
                    module=module,
                    action=action,
                    level=level,
                    status=status,
                    title=title[:240],
                    message=message,
                    query=query,
                    target=target,
                    duration_ms=duration_ms,
                    meta=meta or {},
                )
            )
            await session.commit()
    except Exception:
        # Logging must never break the user-facing workflow.
        return


async def list_app_logs(
    *,
    limit: int = 50,
    offset: int = 0,
    module: str | None = None,
    action: str | None = None,
    level: str | None = None,
    status: str | None = None,
    keyword: str | None = None,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
) -> dict:
    filters = []
    if module:
        filters.append(AppLogModel.module == module)
    if action:
        filters.append(AppLogModel.action == action)
    if level:
        filters.append(AppLogModel.level == level)
    if status:
        filters.append(AppLogModel.status == status)
    if created_from:
        filters.append(AppLogModel.created_at >= created_from)
    if created_to:
        filters.append(AppLogModel.created_at <= created_to)
    if keyword:
        pattern = f"%{keyword.strip()}%"
        filters.append(
            or_(
                AppLogModel.title.ilike(pattern),
                AppLogModel.message.ilike(pattern),
                AppLogModel.query.ilike(pattern),
                AppLogModel.target.ilike(pattern),
                AppLogModel.status.ilike(pattern),
            )
        )

    async with AsyncSessionLocal() as session:
        total_stmt = select(func.count(AppLogModel.id))
        stmt = select(AppLogModel).order_by(AppLogModel.created_at.desc(), AppLogModel.id.desc()).limit(limit).offset(offset)
        if filters:
            total_stmt = total_stmt.where(*filters)
            stmt = stmt.where(*filters)
        total = int(await session.scalar(total_stmt) or 0)
        result = await session.execute(stmt)
        items = [app_log_to_dict(row) for row in result.scalars().all()]
    return {"items": items, "total": total, "limit": limit, "offset": offset}


def app_log_to_dict(log: AppLogModel) -> dict:
    return {
        "id": log.id,
        "module": log.module,
        "module_label": MODULE_LABELS.get(log.module, log.module),
        "action": log.action,
        "action_label": ACTION_LABELS.get(log.action, log.action),
        "level": log.level,
        "status": log.status,
        "status_label": STATUS_LABELS.get(log.status or "", log.status or ""),
        "title": log.title,
        "message": log.message,
        "query": log.query,
        "target": log.target,
        "duration_ms": log.duration_ms,
        "meta": log.meta or {},
        "created_at": log.created_at.isoformat() if log.created_at else None,
    }
