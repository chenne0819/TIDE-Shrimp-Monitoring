from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from ..background_io import run_cancellable_io
from ..database import Job, Track
from ..dates import aware, day_bounds
from ..jobs import lifecycle
from ..jobs.intake import InvalidSubmission, UnsupportedVideo, UploadTooLarge, store_video
from ..measurements import DIMENSIONS, averages, measurement
from ..storage import ARTIFACT_NAMES
from .measurements import legacy_averages


def serialize_job(job: Job):
    prefix = f"/api/jobs/{job.id}"
    return {
        "id": job.id, "filename": job.filename, "pond": job.pond,
        "recorded_at": aware(job.recorded_at).isoformat(), "created_at": aware(job.created_at).isoformat(),
        "status": job.status, "progress": job.progress, "mode": job.mode,
        "water_label": job.water_label, "water_confidence": job.water_confidence,
        "shrimp_count": job.shrimp_count, "avg_length_mm": job.avg_length_mm,
        "avg_width_mm": job.avg_width_mm, "avg_weight_g": job.avg_weight_g,
        "source_video_url": f"{prefix}/video?kind=source" if job.source_browser_path else None,
        "result_video_url": f"{prefix}/video?kind=result" if job.result_path else None,
        "thumbnail_url": f"{prefix}/thumbnail" if job.thumbnail_path else None,
        "error": job.error, "processed_frames": job.processed_frames,
    }


def serialize_jobs(db, jobs):
    corrected = legacy_averages(db, jobs)
    return [{**serialize_job(job), **corrected.get(job.id, {})} for job in jobs]


def track_json(track: Track):
    return {"track_id": track.track_id, "label": track.label, "observations": track.observations,
            **{key: measurement(getattr(track, key)) for key in DIMENSIONS}}


def find_job(db, job_id, *options):
    job = db.get(Job, str(job_id), options=options)
    if job is None:
        raise HTTPException(404, "找不到這筆影片分析")
    return job


def filters(start_date, end_date, pond):
    try:
        start, end = day_bounds(start_date, end_date)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    conditions = []
    if start:
        conditions.append(Job.recorded_at >= start)
    if end:
        conditions.append(Job.recorded_at < end)
    if pond:
        conditions.append(Job.pond == pond)
    return conditions


async def save_upload(sessions, payload, settings):
    return await run_cancellable_io(_persist_upload, sessions, payload, settings)


def _persist_upload(sessions, payload, settings, cancelled):
    try:
        job = store_video(sessions, settings, payload.fields, payload.file.filename or "upload",
                          payload.file.file, cancelled=cancelled)
    except UnsupportedVideo as exc:
        raise HTTPException(415, str(exc)) from exc
    except UploadTooLarge as exc:
        raise HTTPException(413, str(exc)) from exc
    except InvalidSubmission as exc:
        raise HTTPException(422, str(exc)) from exc
    return serialize_job(job) if job else None


def list_jobs(db, start_date, end_date, pond, status, limit, offset):
    where = filters(start_date, end_date, pond)
    if status:
        where.append(Job.status == status)
    total = db.scalar(select(func.count()).select_from(Job).where(*where))
    jobs = db.scalars(select(Job).where(*where).order_by(Job.created_at.desc()).offset(offset).limit(limit)).all()
    return {"items": serialize_jobs(db, jobs), "total": total}


def job_detail(db, job_id):
    job = find_job(db, job_id, selectinload(Job.tracks))
    tracks = [track_json(track) for track in job.tracks]
    summary = serialize_job(job)
    if tracks and job.status == "completed" and "schema_version" not in job.details:
        summary.update(averages(tracks))
    return {**summary, "tracks": tracks,
            "metadata": job.details,
            "artifacts": [{"kind": kind, "label": ARTIFACT_NAMES[kind], "url": f"/api/jobs/{job.id}/artifacts/{kind}"}
                          for kind in job.artifacts if kind in ARTIFACT_NAMES]}


def retry_job(db, job_id):
    try:
        return serialize_job(lifecycle.retry_job(db, job_id))
    except lifecycle.JobNotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except lifecycle.RetryRejected as exc:
        raise HTTPException(409, str(exc)) from exc
