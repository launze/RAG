from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from backend.config import get_settings


DEFAULT_INTENT_MODEL_ID = "aliyun:qwen-flash"
DEFAULT_TOOL_MODEL_ID = "aliyun:qwen-plus"
DEFAULT_ANSWER_MODEL_ID = "aliyun:qwen-plus"


def get_system_settings() -> dict[str, Any]:
    settings = load_system_settings()
    model_ids = enabled_model_ids()
    if not model_ids:
        model_ids = available_model_ids()
    intent_model_id = (
        settings.get("intent_model_id")
        or settings.get("fast_model_id")
        or default_existing_model(DEFAULT_INTENT_MODEL_ID, model_ids)
    )
    tool_model_id = settings.get("tool_model_id") or default_existing_model(DEFAULT_TOOL_MODEL_ID, model_ids)
    answer_model_id = settings.get("answer_model_id") or default_existing_model(DEFAULT_ANSWER_MODEL_ID, model_ids)
    if intent_model_id not in model_ids:
        intent_model_id = default_existing_model(DEFAULT_INTENT_MODEL_ID, model_ids)
    if tool_model_id not in model_ids:
        tool_model_id = default_existing_model(DEFAULT_TOOL_MODEL_ID, model_ids)
    if answer_model_id not in model_ids:
        answer_model_id = default_existing_model(DEFAULT_ANSWER_MODEL_ID, model_ids)
    return {
        "intent_model_id": intent_model_id,
        "tool_model_id": tool_model_id,
        "answer_model_id": answer_model_id,
    }


def update_system_settings(payload: dict[str, Any]) -> dict[str, Any]:
    model_ids = enabled_model_ids()
    if not model_ids:
        raise ValueError("No enabled models available")
    current = load_system_settings()
    current.update(get_system_settings())
    for key in ("intent_model_id", "tool_model_id", "answer_model_id"):
        if key not in payload:
            continue
        value = str(payload.get(key) or "").strip()
        if not value:
            continue
        if value not in model_ids:
            raise ValueError(f"Unknown model id: {value}")
        current[key] = value
    save_system_settings(normalize_model_defaults(current))
    return get_system_settings()


def update_model_enabled(model_id: str, enabled: bool) -> dict[str, Any]:
    all_ids = available_model_ids()
    if model_id not in all_ids:
        raise ValueError(f"Unknown model id: {model_id}")
    settings = load_system_settings()
    model_enabled = load_model_enabled(settings)
    if not enabled:
        currently_enabled = {item["id"] for item in all_model_options() if item.get("enabled", True)}
        if model_id in currently_enabled and len(currently_enabled) <= 1:
            raise ValueError("At least one model must remain enabled")
    model_enabled[model_id] = enabled
    settings["models"] = model_enabled
    normalized = normalize_model_defaults(settings)
    save_system_settings(normalized)
    return next(model for model in all_model_options() if model["id"] == model_id)


def resolve_intent_model_id(override: str | None = None, legacy_fast_model_id: str | None = None) -> str:
    return resolve_model_override(override or legacy_fast_model_id, "intent_model_id")


def resolve_tool_model_id(override: str | None = None) -> str:
    return resolve_model_override(override, "tool_model_id")


def resolve_answer_model_id(override: str | None = None, legacy_model_id: str | None = None) -> str:
    return resolve_model_override(override or legacy_model_id, "answer_model_id")


def resolve_model_override(override: str | None, default_key: str) -> str:
    model_ids = enabled_model_ids()
    if override and override in model_ids:
        return override
    return get_system_settings()[default_key]


def load_system_settings() -> dict[str, Any]:
    path = system_settings_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def save_system_settings(settings: dict[str, Any]) -> None:
    path = system_settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")


def system_settings_path() -> Path:
    return get_settings().project_root / "data" / "processed" / "system-settings.json"


def available_model_ids() -> set[str]:
    return {model["id"] for model in get_settings().chat_model_options}


def enabled_model_ids() -> set[str]:
    return {model["id"] for model in enabled_model_options()}


def all_model_options() -> list[dict[str, Any]]:
    settings = load_system_settings()
    model_enabled = load_model_enabled(settings)
    return [
        {
            **model,
            "enabled": model_enabled.get(model["id"], True),
        }
        for model in get_settings().chat_model_options
    ]


def enabled_model_options() -> list[dict[str, Any]]:
    return [model for model in all_model_options() if model.get("enabled", True)]


def load_model_enabled(settings: dict[str, Any] | None = None) -> dict[str, bool]:
    data = settings if settings is not None else load_system_settings()
    raw = data.get("models", {}) if isinstance(data, dict) else {}
    if not isinstance(raw, dict):
        return {}
    return {str(model_id): bool(enabled) for model_id, enabled in raw.items()}


def normalize_model_defaults(settings: dict[str, Any]) -> dict[str, Any]:
    enabled_ids = {
        model["id"]
        for model in get_settings().chat_model_options
        if load_model_enabled(settings).get(model["id"], True)
    }
    if not enabled_ids:
        raise ValueError("At least one model must remain enabled")
    normalized = dict(settings)
    defaults = get_system_settings_from(normalized, enabled_ids)
    normalized.update(defaults)
    return normalized


def get_system_settings_from(settings: dict[str, Any], model_ids: set[str]) -> dict[str, str]:
    intent_model_id = (
        settings.get("intent_model_id")
        or settings.get("fast_model_id")
        or default_existing_model(DEFAULT_INTENT_MODEL_ID, model_ids)
    )
    tool_model_id = settings.get("tool_model_id") or default_existing_model(DEFAULT_TOOL_MODEL_ID, model_ids)
    answer_model_id = settings.get("answer_model_id") or default_existing_model(DEFAULT_ANSWER_MODEL_ID, model_ids)
    if intent_model_id not in model_ids:
        intent_model_id = default_existing_model(DEFAULT_INTENT_MODEL_ID, model_ids)
    if tool_model_id not in model_ids:
        tool_model_id = default_existing_model(DEFAULT_TOOL_MODEL_ID, model_ids)
    if answer_model_id not in model_ids:
        answer_model_id = default_existing_model(DEFAULT_ANSWER_MODEL_ID, model_ids)
    return {
        "intent_model_id": intent_model_id,
        "tool_model_id": tool_model_id,
        "answer_model_id": answer_model_id,
    }


def default_existing_model(preferred: str, model_ids: set[str]) -> str:
    if preferred in model_ids:
        return preferred
    settings_default = get_settings().default_chat_model_id
    if settings_default in model_ids:
        return settings_default
    for model in get_settings().chat_model_options:
        if model["id"] in model_ids:
            return model["id"]
    return settings_default
