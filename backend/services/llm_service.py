import json
import re
import time
from collections.abc import Awaitable, Callable
from collections.abc import AsyncIterator

import httpx

from backend.config import get_settings


async def chat_text(
    system_prompt: str,
    user_prompt: str,
    model_id: str | None = None,
    temperature: float = 0.2,
) -> tuple[str, dict[str, str]]:
    content, model, _request_payload, _raw_response = await chat_text_with_trace(
        system_prompt,
        user_prompt,
        model_id=model_id,
        temperature=temperature,
    )
    return content, model


async def chat_text_with_trace(
    system_prompt: str,
    user_prompt: str,
    model_id: str | None = None,
    temperature: float = 0.2,
) -> tuple[str, dict[str, str], dict, dict]:
    settings = get_settings()
    model_config = settings.resolve_chat_model(model_id)
    api_key = model_config["api_key"]
    if not api_key or api_key.startswith("sk-xxx"):
        raise RuntimeError(f"LLM API key is not configured for {model_config['id']}")

    request_payload = {
        "model": model_config["model"],
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    try:
        async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
            response = await client.post(
                f"{model_config['api_base'].rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json=request_payload,
            )
    except httpx.ReadTimeout as exc:
        raise RuntimeError(f"LLM chat request timed out after {settings.llm_timeout_seconds}s") from exc
    raise_llm_status(response, "chat completion")
    raw_response = response.json()
    content = raw_response["choices"][0]["message"]["content"]
    return content, {
        "id": model_config["id"],
        "provider": model_config["provider"],
        "model": model_config["model"],
        "label": model_config["label"],
    }, request_payload, raw_response


async def chat_text_stream_with_trace(
    system_prompt: str,
    user_prompt: str,
    model_id: str | None = None,
    temperature: float = 0.2,
) -> AsyncIterator[dict]:
    settings = get_settings()
    model_config = settings.resolve_chat_model(model_id)
    api_key = model_config["api_key"]
    if not api_key or api_key.startswith("sk-xxx"):
        raise RuntimeError(f"LLM API key is not configured for {model_config['id']}")

    model = {
        "id": model_config["id"],
        "provider": model_config["provider"],
        "model": model_config["model"],
        "label": model_config["label"],
    }
    request_payload = {
        "model": model_config["model"],
        "temperature": temperature,
        "stream": True,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    yield {"type": "meta", "model": model, "request": request_payload}

    answer_parts: list[str] = []
    chunks_preview: list[dict] = []
    chunk_count = 0
    finish_reason = None
    async with httpx.AsyncClient(timeout=None) as client:
        async with client.stream(
            "POST",
            f"{model_config['api_base'].rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            json=request_payload,
        ) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if not data or data == "[DONE]":
                    continue
                chunk = json.loads(data)
                chunk_count += 1
                if len(chunks_preview) < 20:
                    chunks_preview.append(chunk)
                choice = (chunk.get("choices") or [{}])[0]
                finish_reason = choice.get("finish_reason") or finish_reason
                delta = (choice.get("delta") or {}).get("content") or ""
                if delta:
                    answer_parts.append(delta)
                    yield {"type": "delta", "delta": delta, "model": model}

    yield {
        "type": "done",
        "answer": "".join(answer_parts),
        "model": model,
        "request": request_payload,
        "raw_response": {
            "stream": True,
            "chunk_count": chunk_count,
            "finish_reason": finish_reason,
            "chunks_preview": chunks_preview,
        },
    }


async def chat_json(system_prompt: str, user_prompt: str, temperature: float = 0.1, model_id: str | None = None) -> dict:
    parsed, _raw, _model = await chat_json_with_raw(system_prompt, user_prompt, temperature=temperature, model_id=model_id)
    return parsed


async def chat_json_with_raw(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.1,
    model_id: str | None = None,
) -> tuple[dict, str, dict[str, str]]:
    settings = get_settings()
    model_config = settings.resolve_chat_model(model_id) if model_id else legacy_json_model_config(settings)
    api_key = model_config["api_key"]
    if not api_key or api_key.startswith("sk-xxx"):
        raise RuntimeError(f"LLM API key is not configured for {model_config['id']}")

    request_payload = {
        "model": model_config["model"],
        "temperature": temperature,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    try:
        async with httpx.AsyncClient(timeout=settings.llm_json_timeout_seconds) as client:
            response = await client.post(
                f"{model_config['api_base'].rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json=request_payload,
            )
    except httpx.ReadTimeout as exc:
        raise RuntimeError(f"LLM JSON request timed out after {settings.llm_json_timeout_seconds}s") from exc
    raise_llm_status(response, "json chat completion")
    content = response.json()["choices"][0]["message"]["content"]
    visible_content = strip_think_tags(content)
    return parse_json_content(visible_content), visible_content, public_model_config(model_config)


async def chat_json_stream_with_raw(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.1,
    model_id: str | None = None,
    on_progress: Callable[[dict], Awaitable[None]] | None = None,
) -> tuple[dict, str, dict[str, str], dict]:
    settings = get_settings()
    model_config = settings.resolve_chat_model(model_id) if model_id else legacy_json_model_config(settings)
    api_key = model_config["api_key"]
    if not api_key or api_key.startswith("sk-xxx"):
        raise RuntimeError(f"LLM API key is not configured for {model_config['id']}")

    request_payload = {
        "model": model_config["model"],
        "temperature": temperature,
        "stream": True,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    content_parts: list[str] = []
    chunks_preview: list[dict] = []
    chunk_count = 0
    first_chunk_ms = None
    finish_reason = None
    started = time.perf_counter()
    last_progress = 0.0
    model = public_model_config(model_config)

    async def emit_progress(force: bool = False) -> None:
        nonlocal last_progress
        if not on_progress:
            return
        now = time.perf_counter()
        if not force and now - last_progress < 0.5:
            return
        last_progress = now
        raw = "".join(content_parts)
        await on_progress(
            {
                "status": "streaming",
                "model": model,
                "elapsed_ms": int((now - started) * 1000),
                "first_chunk_ms": first_chunk_ms,
                "chunk_count": chunk_count,
                "received_chars": len(raw),
                "preview": preview_stream_text(raw),
                "finish_reason": finish_reason,
            }
        )

    try:
        timeout = httpx.Timeout(
            connect=min(settings.llm_json_timeout_seconds, 30),
            read=settings.llm_json_timeout_seconds,
            write=60,
            pool=30,
        )
        async with httpx.AsyncClient(timeout=timeout) as client:
            async with client.stream(
                "POST",
                f"{model_config['api_base'].rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json=request_payload,
            ) as response:
                if response.status_code >= 400:
                    body = (await response.aread()).decode("utf-8", errors="replace")
                    raise RuntimeError(f"LLM json chat completion stream failed: {response.status_code} {body[:1000]}")
                await emit_progress(force=True)
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if not data:
                        continue
                    if data == "[DONE]":
                        break
                    chunk = json.loads(data)
                    chunk_count += 1
                    if first_chunk_ms is None:
                        first_chunk_ms = int((time.perf_counter() - started) * 1000)
                    if len(chunks_preview) < 20:
                        chunks_preview.append(chunk)
                    choice = (chunk.get("choices") or [{}])[0]
                    finish_reason = choice.get("finish_reason") or finish_reason
                    delta = (choice.get("delta") or {}).get("content") or ""
                    if delta:
                        content_parts.append(delta)
                    await emit_progress()
    except httpx.ReadTimeout as exc:
        raise RuntimeError(f"LLM JSON stream request timed out after {settings.llm_json_timeout_seconds}s") from exc

    raw_content = "".join(content_parts)
    visible_content = strip_think_tags(raw_content)
    await emit_progress(force=True)
    trace = {
        "stream": True,
        "chunk_count": chunk_count,
        "first_chunk_ms": first_chunk_ms,
        "finish_reason": finish_reason,
        "chunks_preview": chunks_preview,
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
    }
    return parse_json_content(visible_content), visible_content, model, trace


def legacy_json_model_config(settings) -> dict[str, str]:
    return {
        "id": f"legacy:{settings.llm_model}",
        "provider": "legacy",
        "model": settings.llm_model,
        "label": settings.llm_model,
        "api_base": settings.resolved_llm_api_base,
        "api_key": settings.resolved_llm_api_key,
    }


def public_model_config(model_config: dict[str, str]) -> dict[str, str]:
    return {
        "id": model_config["id"],
        "provider": model_config["provider"],
        "model": model_config["model"],
        "label": model_config["label"],
    }


def parse_json_content(content: str) -> dict:
    content = strip_think_tags(content)
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", content, flags=re.S)
        if not match:
            raise
        return json.loads(match.group(0))


def strip_think_tags(content: str) -> str:
    return re.sub(r"<think\b[^>]*>.*?</think>", "", content, flags=re.I | re.S).strip()


def preview_stream_text(content: str, limit: int = 1200) -> str:
    visible = strip_think_tags(content)
    compact = re.sub(r"\s+", " ", visible).strip()
    if len(compact) <= limit:
        return compact
    return compact[-limit:]


def raise_llm_status(response: httpx.Response, operation: str) -> None:
    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        raise RuntimeError(f"LLM {operation} failed: {response.status_code} {response.text[:1000]}") from exc
