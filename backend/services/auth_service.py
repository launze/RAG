import hashlib
import hmac

from backend.config import get_settings


def auth_token() -> str:
    settings = get_settings()
    payload = f"{settings.app_name}:{settings.system_password}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_password(password: str) -> bool:
    return hmac.compare_digest(password, get_settings().system_password)


def verify_token(token: str | None) -> bool:
    return bool(token) and hmac.compare_digest(token, auth_token())
