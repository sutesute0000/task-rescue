from __future__ import annotations

from pathlib import Path
from fastapi import APIRouter, HTTPException

from app.core.config import settings
from app.models.schemas import BatchRunRequest
from app.services.learning.batch_runner import run_learning_batch
from app.services.logs.loader import list_log_files
from app.services.state import repo

router = APIRouter(prefix="/api/batch", tags=["batch"])


@router.get("/next")
def next_batch():
    files = list_log_files()
    processed = repo.list_processed()
    nxt = None
    for f in files:
        if f not in processed:
            nxt = f
            break
    return {"next_log_file": nxt, "processed_count": len(processed), "total_logs": len(files)}


@router.post("/run")
def run_batch(req: BatchRunRequest):
    files = list_log_files()
    processed = repo.list_processed()
    log_file = req.log_file

    if not log_file:
        log_file = None
        for f in files:
            if f not in processed:
                log_file = f
                break

    if not log_file:
        return {"message": "No pending logs", "processed_count": len(processed), "total_logs": len(files)}

    if log_file not in files:
        raise HTTPException(status_code=404, detail="log_file not found")

    try:
        result = run_learning_batch(log_file)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
