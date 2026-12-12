from pathlib import Path
from uuid import uuid4
import shutil

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from ..analyzer_config import MODULES, RETIRED_MODE_MESSAGE
from ..background_io import run_cancellable_io
from ..database import Job, Track, utcnow
from ..storage import ARTIFACT_NAMES, VIDEO_EXTENSIONS, aware, clean_filename, day_bounds, parse_recorded_at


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


def track_json(track: Track):
    return {key: getattr(track, key) for key in ("track_id", "label", "observations", "length_mm", "width_mm", "weight_g")}


def find_job(db, job_id, *options):
    job = db.get(Job, str(job_id), options=options)
    if job is None:
        raise HTTPException(404, "找不到這筆影片分析")
    return job


def filters(start_date, end_date, pond):
    start, end = day_bounds(start_date, end_date)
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
    file = payload.file
    pond, recorded_at, mode, water_policy, max_frames = (
        payload.fields.pond, payload.fields.recorded_at, payload.fields.mode,
        payload.fields.water_policy, payload.fields.max_frames,
    )
    pond = pond.strip()
    if not pond or len(pond) > 80 or any(ord(char) < 32 for char in pond):
        raise HTTPException(422, "池別需為 1 至 80 字元")
    if max_frames is not None and max_frames <= 0:
        raise HTTPException(422, "測試幀數必須大於零")
    timestamp = parse_recorded_at(recorded_at)
    filename = clean_filename(file.filename or "upload")
    suffix = Path(filename).suffix.lower()
    if suffix not in VIDEO_EXTENSIONS:
        raise HTTPException(415, "支援 MP4、MOV、AVI、MKV、WEBM 影片")
    job_id = str(uuid4())
    directory = settings.storage_root / "jobs" / job_id
    directory.mkdir(parents=True)
    path = directory / f"original{suffix}"
    committed = False
    try:
        size = 0
        with path.open("wb") as target:
            while chunk := file.file.read(1024 * 1024):
                if cancelled.is_set():
                    return
                size += len(chunk)
                if size > settings.max_upload_bytes:
                    raise HTTPException(413, "影片超過上傳大小限制")
                target.write(chunk)
        if cancelled.is_set():
            return
        if size == 0:
            raise HTTPException(422, "影片是空檔案")
        job = Job(id=job_id, filename=filename, pond=pond, recorded_at=timestamp,
                  mode=mode, water_policy=water_policy, max_frames=max_frames,
                  source_path=path.relative_to(settings.storage_root).as_posix())
        with sessions() as db:
            db.add(job)
            db.commit()
            committed = True
            return serialize_job(job)
    finally:
        # Cancellation must not interrupt removal of an uncommitted copy.
        # receive_upload owns the input spool and closes it synchronously.
        if not committed:
            shutil.rmtree(directory, ignore_errors=True)


def list_jobs(db, start_date, end_date, pond, status, limit, offset):
    where = filters(start_date, end_date, pond)
    if status:
        where.append(Job.status == status)
    total = db.scalar(select(func.count()).select_from(Job).where(*where))
    jobs = db.scalars(select(Job).where(*where).order_by(Job.created_at.desc()).offset(offset).limit(limit)).all()
    return {"items": [serialize_job(job) for job in jobs], "total": total}


def job_detail(db, job_id):
    job = find_job(db, job_id, selectinload(Job.tracks))
    return {**serialize_job(job), "tracks": [track_json(track) for track in job.tracks],
            "metadata": job.details,
            "artifacts": [{"kind": kind, "label": ARTIFACT_NAMES[kind], "url": f"/api/jobs/{job.id}/artifacts/{kind}"}
                          for kind in job.artifacts if kind in ARTIFACT_NAMES]}


def retry_job(db, job_id):
    job = db.scalar(select(Job).where(Job.id == str(job_id)).options(selectinload(Job.tracks)).with_for_update())
    if job is None:
        raise HTTPException(404, "找不到這筆影片分析")
    if job.mode not in MODULES:
        raise HTTPException(409, RETIRED_MODE_MESSAGE)
    if job.status not in {"failed", "stopped"}:
        raise HTTPException(409, "只有失敗或停止的分析可以重新排程")
    job.status, job.progress, job.error = "queued", 0, None
    job.updated_at, job.worker_id, job.lease_until = utcnow(), None, None
    job.result_path = None
    job.water_label = job.water_confidence = None
    job.avg_length_mm = job.avg_width_mm = job.avg_weight_g = None
    job.shrimp_count = job.processed_frames = 0
    job.tracks.clear()
    job.artifacts, job.details = {}, {}
    db.commit()
    return serialize_job(job)
