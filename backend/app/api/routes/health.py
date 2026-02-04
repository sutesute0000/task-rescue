from fastapi import APIRouter
from app.utils.time import now_iso

router = APIRouter(tags=["health"])


@router.get("/healthz")
def healthz():
    return {"ok": True}


@router.get("/api/health")
def api_health():
    return {"status": "healthy", "timestamp": now_iso()}
