from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Security

from ..dependencies import AppSettings, Database, csrf_header
from ..schemas import JobDetail, JobList, JobResponse, JobStatus
from ..services import jobs
from ..uploads import UPLOAD_OPENAPI, UploadPayload, receive_upload


router = APIRouter()


@router.post("/api/jobs", status_code=202, response_model=JobResponse, dependencies=[Security(csrf_header)], openapi_extra=UPLOAD_OPENAPI)
async def upload(request: Request, payload: Annotated[UploadPayload, Depends(receive_upload)], settings: AppSettings):
    return await jobs.save_upload(request.app.state.sessions, payload, settings)


@router.get("/api/jobs", response_model=JobList)
def list_jobs(db: Database, start_date: date | None = None, end_date: date | None = None,
              pond: str | None = None, status: JobStatus | None = None,
              limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    return jobs.list_jobs(db, start_date, end_date, pond, status, limit, offset)


@router.get("/api/jobs/{job_id}", response_model=JobDetail)
def detail(job_id: UUID, db: Database):
    return jobs.job_detail(db, job_id)


@router.post("/api/jobs/{job_id}/retry", status_code=202, response_model=JobResponse, dependencies=[Security(csrf_header)])
def retry(job_id: UUID, db: Database):
    return jobs.retry_job(db, job_id)
