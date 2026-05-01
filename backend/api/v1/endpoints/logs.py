from datetime import datetime

from fastapi import APIRouter, Query

from backend.services.app_logs import list_app_logs


router = APIRouter()


@router.get("/")
async def logs(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    module: str | None = Query(default=None),
    action: str | None = Query(default=None),
    level: str | None = Query(default=None),
    status: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
    created_from: datetime | None = Query(default=None),
    created_to: datetime | None = Query(default=None),
):
    return await list_app_logs(
        limit=limit,
        offset=offset,
        module=module,
        action=action,
        level=level,
        status=status,
        keyword=keyword,
        created_from=created_from,
        created_to=created_to,
    )
