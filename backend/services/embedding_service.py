import httpx

from backend.config import get_settings


EMBEDDING_MODEL_ALIASES = {
    "qwen-embedding-8b": "text-embedding-v4",
    "qwen3-embedding-8b": "text-embedding-v4",
    "qwen3-embedding": "text-embedding-v4",
}


async def embed_texts(texts: list[str]) -> list[list[float]]:
    settings = get_settings()
    api_key = settings.resolved_embedding_api_key
    if not api_key or api_key.startswith("sk-xxx"):
        raise RuntimeError("Embedding API key is not configured")

    model = EMBEDDING_MODEL_ALIASES.get(settings.embedding_model.lower(), settings.embedding_model)
    payload = {
        "model": model,
        "input": texts,
        "encoding_format": "float",
    }
    if model in {"text-embedding-v3", "text-embedding-v4"}:
        payload["dimensions"] = settings.embedding_dimensions

    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.post(
            f"{settings.resolved_embedding_api_base.rstrip('/')}/embeddings",
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
        )
        if response.status_code != 404:
            raise_with_detail(response)
            data = response.json().get("data", [])
            return [item["embedding"] for item in sorted(data, key=lambda item: item.get("index", 0))]

        response = await client.post(
            "https://dashscope.aliyuncs.com/api/v1/services/embeddings/text-embedding/text-embedding",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"model": model, "input": {"texts": texts}, "parameters": {"dimension": settings.embedding_dimensions}},
        )
        raise_with_detail(response)
        embeddings = response.json().get("output", {}).get("embeddings", [])
        return [item["embedding"] for item in sorted(embeddings, key=lambda item: item.get("text_index", 0))]


async def embed_text(text: str) -> list[float]:
    return (await embed_texts([text]))[0]


def raise_with_detail(response: httpx.Response) -> None:
    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(f"Embedding API failed: {response.status_code} {response.text[:1000]}") from exc
