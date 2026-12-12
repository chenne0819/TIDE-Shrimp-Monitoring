from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from ..dependencies import AppSettings, Database
from ..schemas import Health, HealthUnavailable, LocalSession
from ..services.system import worker_status


router = APIRouter()


@router.get("/api/health", response_model=Health, responses={503: {"model": HealthUnavailable}})
def health(db: Database, settings: AppSettings):
    try:
        worker = worker_status(db, settings.lease_seconds)
        return {"status": "ok", "database": "connected", "worker": worker}
    except Exception:
        return JSONResponse(status_code=503, content={"status": "unavailable", "database": "disconnected", "worker": "unknown"})


@router.get("/api/session", response_model=LocalSession)
def local_session(request: Request, response: Response, settings: AppSettings):
    response.headers["Cache-Control"] = "no-store"
    return {"csrf_token": request.app.state.csrf_token, "max_upload_bytes": settings.max_upload_bytes}
