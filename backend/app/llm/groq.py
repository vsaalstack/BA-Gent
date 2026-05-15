"""Groq chat completions (OpenAI-compatible HTTP API)."""

from __future__ import annotations

import asyncio
import logging
import random
import re
from typing import Any

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class GroqError(Exception):
    def __init__(self, message: str, status_code: int | None = None, body: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.body = body


def _flatten_error_message(data: Any) -> str:
    if not isinstance(data, dict):
        return str(data)
    err = data.get("error", data)
    if isinstance(err, dict):
        return str(err.get("message") or err)
    return str(err)


def _is_rate_limited(status_code: int, message: str) -> bool:
    if status_code == 429:
        return True
    low = message.lower()
    return (
        "rate limit" in low
        or "tokens per minute" in low
        or " tpm " in low
        or "tpm:" in low
        or "too many requests" in low
    )


def _sleep_seconds_for_rate_limit(status_code: int, message: str, headers: httpx.Headers) -> float:
    """Groq often says 'try again in 28.755s'; honor Retry-After when present."""
    ra = headers.get("retry-after") or headers.get("Retry-After")
    if ra:
        try:
            return min(120.0, max(1.0, float(ra)))
        except ValueError:
            pass
    m = re.search(r"try again in (\d+(?:\.\d+)?)\s*s", message, flags=re.IGNORECASE)
    if m:
        return min(120.0, max(1.0, float(m.group(1)) + 0.5))
    if status_code == 429:
        return 15.0
    return 8.0


async def chat_completion(
    messages: list[dict[str, str]],
    *,
    model: str | None = None,
    temperature: float = 0.2,
    max_tokens: int | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    key = (settings.groq_api_key or "").strip()
    if not key:
        raise GroqError("GROQ_API_KEY is not set")

    use_model = (model or settings.groq_model).strip()
    base = settings.groq_base_url.rstrip("/")
    url = f"{base}/chat/completions"

    payload: dict[str, Any] = {
        "model": use_model,
        "messages": messages,
        "temperature": temperature,
    }
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens

    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
    }

    max_retries = max(0, int(settings.groq_rate_limit_max_retries))
    client_kw: dict[str, object] = {"timeout": 120.0, "trust_env": settings.groq_http_trust_env}

    last_err: GroqError | None = None
    for attempt in range(max_retries + 1):
        try:
            async with httpx.AsyncClient(**client_kw) as client:
                resp = await client.post(url, json=payload, headers=headers)
        except httpx.RequestError as e:
            raise GroqError(
                "Cannot reach Groq API (DNS or network). On Windows, [Errno 11001] getaddrinfo failed "
                "usually means the host could not be resolved or a bad HTTP(S)_PROXY is set. "
                "Check internet/DNS for api.groq.com, verify GROQ_BASE_URL, and try GROQ_HTTP_TRUST_ENV=false "
                "in backend/.env to bypass system proxy environment variables. "
                f"Original error: {e}"
            ) from e

        try:
            data = resp.json()
        except Exception:
            data = {"raw": resp.text}

        if resp.status_code < 400:
            return data

        err_msg = _flatten_error_message(data)
        last_err = GroqError(str(err_msg), status_code=resp.status_code, body=data)

        if attempt < max_retries and _is_rate_limited(resp.status_code, err_msg):
            sleep_s = _sleep_seconds_for_rate_limit(resp.status_code, err_msg, resp.headers)
            # jitter reduces thundering herd if multiple workers retry together
            sleep_s += random.uniform(0.25, 1.25)
            logger.warning(
                "Groq rate limited (attempt %s/%s); sleeping %.1fs then retrying. Model=%s",
                attempt + 1,
                max_retries + 1,
                sleep_s,
                use_model,
            )
            await asyncio.sleep(sleep_s)
            continue

        raise last_err

    if last_err:
        raise last_err
    raise GroqError("Groq request failed with no response")
