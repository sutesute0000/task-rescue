"""
Task Rescue System - Backend API
FastAPI + Vertex AI Gemini
System2(Learning/Stats) + System1(GenAI Self-Heal) + Expert SBAR
"""

from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"
load_dotenv(dotenv_path=ENV_PATH, override=False)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api.routes.health import router as health_router
from app.api.routes.logs import router as logs_router
from app.api.routes.batch import router as batch_router
from app.api.routes.execution import router as execution_router
from app.api.routes.run_batch import router as run_router
from app.services.ai.agent import init_vertex_ai, ensure_gemini_initialized
from app.services.state.db import init_db
from app.api.routes.dashboard import router as dashboard_router

app = FastAPI(title="Task Rescue System", version="2.0.0")
app.include_router(dashboard_router)

@app.on_event("startup")
async def _startup():
    print("[startup] init_db start", flush=True)
    init_db()
    print("[startup] init_db ok", flush=True)

   

allow_origins = settings.CORS_ALLOW_ORIGINS
origins = ["*"] if allow_origins == "*" or allow_origins == ["*"] else allow_origins

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(logs_router)
app.include_router(batch_router)
app.include_router(execution_router)
app.include_router(run_router)
app.include_router(dashboard_router)