"""Аутентификация и авторизация.

Реализованы два механизма: служебный ключ ``X-API-Key`` для шлюзов и
маркер JWT (HS256) для пользовательских сессий. Подпись и проверка
выполняются стандартной библиотекой, внешние зависимости не нужны.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, Request, status

from ..config import get_settings

ALGORITHM = "HS256"


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_token(subject: str, role: str = "operator", ttl_minutes: int | None = None) -> str:
    """Формирует подписанный маркер доступа."""

    settings = get_settings()
    ttl = ttl_minutes if ttl_minutes is not None else settings.api.token_ttl_minutes
    header = {"alg": ALGORITHM, "typ": "JWT"}
    payload = {
        "sub": subject,
        "role": role,
        "iat": int(time.time()),
        "exp": int(time.time() + ttl * 60),
    }
    segments = [
        _b64encode(json.dumps(header, separators=(",", ":")).encode()),
        _b64encode(json.dumps(payload, separators=(",", ":")).encode()),
    ]
    signing_input = ".".join(segments).encode()
    signature = hmac.new(settings.api.jwt_secret.encode(), signing_input, hashlib.sha256).digest()
    segments.append(_b64encode(signature))
    return ".".join(segments)


def decode_token(token: str) -> dict[str, Any]:
    """Проверяет подпись и срок действия, возвращает полезную нагрузку."""

    settings = get_settings()
    try:
        head, body, signature = token.split(".")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="некорректный маркер") from exc

    signing_input = f"{head}.{body}".encode()
    expected = hmac.new(settings.api.jwt_secret.encode(), signing_input, hashlib.sha256).digest()
    if not hmac.compare_digest(_b64decode(signature), expected):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="подпись не совпадает")

    payload = json.loads(_b64decode(body))
    if payload.get("exp", 0) < int(time.time()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="срок действия истёк")
    return payload


async def current_principal(request: Request) -> dict[str, Any]:
    """FastAPI-зависимость: определяет пользователя по ключу или JWT."""

    settings = get_settings()
    api_key = request.headers.get("X-API-Key")
    if api_key and hmac.compare_digest(api_key, settings.api.api_key):
        return {"sub": "gateway", "role": "admin", "via": "api-key"}

    header = request.headers.get("Authorization", "")
    if header.lower().startswith("bearer "):
        payload = decode_token(header[7:].strip())
        payload["via"] = "jwt"
        return payload

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="требуется заголовок X-API-Key или Bearer-маркер",
        headers={"WWW-Authenticate": "Bearer"},
    )


def expires_at(minutes: int | None = None) -> str:
    settings = get_settings()
    ttl = minutes if minutes is not None else settings.api.token_ttl_minutes
    return (datetime.now(tz=timezone.utc) + timedelta(minutes=ttl)).isoformat()
