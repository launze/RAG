from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from backend.services.tool_registry import execute_registered_tool, get_fulltext, list_tool_templates, update_tool_enabled


router = APIRouter()


class ToolExecuteRequest(BaseModel):
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class ToolUpdateRequest(BaseModel):
    enabled: bool


@router.get("/")
async def tools():
    return {"tools": list_tool_templates()}


@router.patch("/{name}")
async def update_tool(name: str, request: ToolUpdateRequest):
    try:
        return update_tool_enabled(name, request.enabled)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Tool not found") from exc


@router.post("/execute")
async def execute_tool(request: ToolExecuteRequest):
    try:
        return await execute_registered_tool(request.name, request.arguments)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Tool not found") from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=f"Tool is disabled: {exc}") from exc


@router.get("/document-fulltext")
async def document_fulltext(
    document_id: int | None = Query(default=None),
    relative_path: str | None = Query(default=None),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20000, ge=1, le=100000),
):
    try:
        return await get_fulltext(document_id=document_id, relative_path=relative_path, offset=offset, limit=limit)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
