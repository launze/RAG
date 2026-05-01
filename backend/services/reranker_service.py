import httpx

from backend.config import get_settings


async def rerank(query: str, documents: list[str], top_n: int | None = None) -> list[dict]:
    settings = get_settings()
    api_key = settings.resolved_reranker_api_key
    if not api_key or api_key.startswith("sk-xxx"):
        raise RuntimeError("Reranker API key is not configured")

    top_n = top_n or min(settings.rerank_top_n, len(documents))
    async with httpx.AsyncClient(timeout=settings.rerank_timeout_seconds) as client:
        response = await client.post(
            f"{settings.resolved_dashscope_base.rstrip('/')}/services/rerank/text-rerank/text-rerank",
            headers={"Authorization": f"Bearer {api_key}"},
            json={
                "model": settings.reranker_model,
                "input": {"query": query, "documents": documents},
                "parameters": {"top_n": top_n, "return_documents": False},
            },
        )
    response.raise_for_status()
    return response.json().get("output", {}).get("results", [])
