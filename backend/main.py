from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

from backend.api.v1.router import api_router
from backend.config import get_settings
from backend.db.session import AsyncSessionLocal, init_db
from backend.services.auth_service import verify_token
from backend.services.document_pipeline.persistence import load_store_from_database
from backend.services.document_pipeline.pipeline import get_document_store


settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    store = get_document_store()
    await init_db()
    async with AsyncSessionLocal() as session:
        await load_store_from_database(session, store)
    yield


app = FastAPI(title=settings.app_name, version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(api_router, prefix=settings.api_prefix)


@app.middleware("http")
async def require_auth(request, call_next):
    path = request.url.path
    public_paths = {
        "/",
        f"{settings.api_prefix}/auth/login",
        f"{settings.api_prefix}/system/health",
    }
    if request.method == "OPTIONS" or path in public_paths or path.startswith("/docs") or path.startswith("/openapi"):
        return await call_next(request)
    if path.startswith(settings.api_prefix):
        authorization = request.headers.get("authorization", "")
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "bearer" or not verify_token(token):
            return JSONResponse({"detail": "Not authenticated"}, status_code=401)
    return await call_next(request)


@app.get("/")
async def root():
    return {"name": settings.app_name, "docs": "/docs", "api_prefix": settings.api_prefix}
