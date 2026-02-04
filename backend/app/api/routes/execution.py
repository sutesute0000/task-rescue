from __future__ import annotations

from datetime import datetime
from fastapi import APIRouter, HTTPException

from app.models.schemas import InterveneRequest
from app.services.execution.engine import detect_alerts, intervene
from app.utils.time import now_iso

router = APIRouter(prefix="/api/execution", tags=["execution"])


@router.get("/alerts")
def alerts(limit: int = 20):
    return {"asof": now_iso(), "alerts": detect_alerts(limit=limit)}


@router.post("/intervene")
async def do_intervene(req: InterveneRequest):
    try:
        return await intervene(req.thread_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
