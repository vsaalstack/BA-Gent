import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app.api.router import api_router
from app.core.config import get_settings
from app.db.session import init_db
from app import models  # noqa: F401 — register mappers
from app.vectorstore.chroma_kb import seed_knowledge_if_empty
from app.auth.bootstrap import ensure_default_workspace_user

_log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if settings.database_init_on_startup:
        try:
            await init_db()
        except Exception as e:
            _log.exception(
                "MySQL init failed — server still starts; fix DATABASE_URL / XAMPP MySQL / database `ba_agent`. Error: %s",
                e,
            )
    try:
        await ensure_default_workspace_user()
    except Exception as e:
        _log.warning("Bootstrap user skipped: %s", e)
    if settings.chroma_enabled:
        try:
            await asyncio.to_thread(seed_knowledge_if_empty)
        except Exception as e:
            _log.warning("Chroma seed skipped: %s", e)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router, prefix="/api")
    return app


app = create_app()


@app.get("/")
async def root():
    """Many people open http://127.0.0.1:8000/ — send them to Swagger."""
    return RedirectResponse(url="/docs")


@app.get("/health")
async def health():
    return {"status": "ok"}
