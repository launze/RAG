from fastapi import APIRouter

from backend.api.v1.endpoints import auth, chat, documents, logs, retrieval, system, tags, testsets, tools


api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(system.router, prefix="/system", tags=["system"])
api_router.include_router(documents.router, prefix="/documents", tags=["documents"])
api_router.include_router(retrieval.router, prefix="/retrieval", tags=["retrieval"])
api_router.include_router(chat.router, prefix="/chat", tags=["chat"])
api_router.include_router(logs.router, prefix="/logs", tags=["logs"])
api_router.include_router(tools.router, prefix="/tools", tags=["tools"])
api_router.include_router(tags.router, prefix="/tags", tags=["tags"])
api_router.include_router(testsets.router, prefix="/testsets", tags=["testsets"])
