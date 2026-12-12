from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse

from ..dependencies import AppSettings, Database
from ..services.jobs import find_job
from ..services.media import artifact_path, thumbnail_path, video_path
from ..storage import video_response


router = APIRouter()


@router.get("/api/jobs/{job_id}/video")
@router.head("/api/jobs/{job_id}/video", include_in_schema=False)
def video(job_id: UUID, request: Request, db: Database, settings: AppSettings, kind: Literal["source", "result"] = "result"):
    job = find_job(db, job_id)
    path = video_path(job, settings.storage_root, kind)
    return video_response(path, request.headers.get("range"), request.method == "HEAD")


@router.get("/api/jobs/{job_id}/thumbnail")
@router.head("/api/jobs/{job_id}/thumbnail", include_in_schema=False)
def thumbnail(job_id: UUID, db: Database, settings: AppSettings):
    job = find_job(db, job_id)
    return FileResponse(thumbnail_path(job, settings.storage_root), media_type="image/jpeg")


@router.get("/api/jobs/{job_id}/artifacts/{kind}")
@router.head("/api/jobs/{job_id}/artifacts/{kind}", include_in_schema=False)
def artifact(job_id: UUID, kind: str, db: Database, settings: AppSettings):
    job = find_job(db, job_id)
    path = artifact_path(job, settings.storage_root, kind)
    media_type = "application/json" if path.suffix == ".json" else "text/csv; charset=utf-8"
    return FileResponse(path, filename=f"{job.id}-{kind}{path.suffix}", media_type=media_type)
