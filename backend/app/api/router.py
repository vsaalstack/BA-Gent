from fastapi import APIRouter

from app.api.routes import agents as agents_routes
from app.api.routes import health as health_routes
from app.api.routes import stats as stats_routes
from app.api.routes import knowledge as knowledge_routes
from app.api.routes import llm as llm_routes
from app.api.routes import logs as logs_routes
from app.api.routes import pipeline as pipeline_routes
from app.api.routes import project_uploads as project_upload_routes
from app.api.routes import projects as project_routes
from app.api.routes import sow as sow_routes

api_router = APIRouter()
api_router.include_router(health_routes.router, tags=["meta"])
api_router.include_router(stats_routes.router, prefix="/stats", tags=["stats"])
api_router.include_router(agents_routes.router, prefix="/agents", tags=["agents"])
api_router.include_router(llm_routes.router, prefix="/llm", tags=["llm"])
api_router.include_router(knowledge_routes.router, prefix="/knowledge", tags=["knowledge"])
api_router.include_router(project_routes.router, prefix="/projects", tags=["projects"])
api_router.include_router(project_upload_routes.router, prefix="/projects", tags=["uploads"])
api_router.include_router(sow_routes.router, prefix="/projects", tags=["sow"])
api_router.include_router(pipeline_routes.router, prefix="/projects", tags=["pipeline"])
api_router.include_router(logs_routes.router, prefix="/projects", tags=["logs"])
