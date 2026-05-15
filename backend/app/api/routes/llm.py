from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.config import _ENV_FILE, get_settings
from app.llm.groq import GroqError, chat_completion

router = APIRouter()


@router.get("/status")
async def groq_status():
    """Whether Groq is configured (no API call)."""
    s = get_settings()
    key = (s.groq_api_key or "").strip()
    return {
        "groq_configured": bool(key),
        "env_file": str(_ENV_FILE),
        "env_file_exists": _ENV_FILE.is_file(),
        "model_default": s.groq_model,
    }


class ChatMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(..., min_length=1)


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(..., min_length=1)
    model: str | None = None
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1, le=128_000)


class ChatResponse(BaseModel):
    content: str
    model: str | None = None
    usage: dict[str, Any] | None = None
    raw: dict[str, Any]


@router.post("/chat", response_model=ChatResponse)
async def groq_chat(body: ChatRequest):
    """Run a chat completion via Groq (OpenAI-compatible API)."""
    msgs = [m.model_dump() for m in body.messages]
    try:
        data = await chat_completion(
            msgs,
            model=body.model,
            temperature=body.temperature,
            max_tokens=body.max_tokens,
        )
    except GroqError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e

    choices = data.get("choices") or []
    if not choices:
        raise HTTPException(status_code=502, detail="Empty response from Groq")
    message = choices[0].get("message") or {}
    content = message.get("content")
    if not content:
        raise HTTPException(status_code=502, detail="No message content from Groq")

    return ChatResponse(
        content=content,
        model=data.get("model"),
        usage=data.get("usage"),
        raw=data,
    )
