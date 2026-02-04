from fastapi import APIRouter, HTTPException, Query

from app.services.logs.loader import list_log_files, load_log_json

router = APIRouter(prefix="/api", tags=["logs"])


@router.get("/logs")
def get_logs():
    return {"files": list_log_files()}


@router.get("/logs/raw")
def get_log_raw(log_file: str = Query(..., description="backend/data/logs 配下のファイル名")):
    try:
        return load_log_json(log_file)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
