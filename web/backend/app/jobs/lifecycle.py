"""Short, transaction-scoped operations. Never hold a row lock across external work."""
from datetime import timedelta
import logging
from pathlib import Path
import time

from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from ..analyzer_config import MODULES, RETIRED_MODE_MESSAGE
from ..config import Settings
from ..database import Job, Track, Worker, utcnow
from ..results import InvalidExport

LOG = logging.getLogger("tide.worker")


class RetiredJobMode(ValueError):
    pass


class RetryRejected(ValueError):
    pass


class JobNotFound(LookupError):
    pass


class LostLease(RuntimeError):
    pass


def retry_job(db, job_id) -> Job:
    job = db.scalar(select(Job).where(Job.id == str(job_id)).options(selectinload(Job.tracks)).with_for_update())
    if job is None:
        raise JobNotFound("找不到這筆影片分析")
    if job.mode not in MODULES:
        raise RetryRejected(RETIRED_MODE_MESSAGE)
    if job.status not in {"failed", "stopped"}:
        raise RetryRejected("只有失敗或停止的分析可以重新排程")
    job.status, job.progress, job.error = "queued", 0, None
    job.updated_at, job.worker_id, job.lease_until = utcnow(), None, None
    job.result_path = None
    job.water_label = job.water_confidence = None
    job.avg_length_mm = job.avg_width_mm = job.avg_weight_g = None
    job.shrimp_count = job.processed_frames = 0
    job.tracks.clear()
    job.artifacts, job.details = {}, {}
    db.commit()
    return job


class JobLifecycle:
    def __init__(self, sessions, settings: Settings, worker_id: str):
        self.sessions = sessions
        self.settings = settings
        self.worker_id = worker_id
        self.last_pulse = 0.0

    def heartbeat(self, job_id: str | None = None, progress: int | None = None, force=False):
        if not force and time.monotonic() - self.last_pulse < 5:
            return
        now = utcnow()
        with self.sessions() as db:
            worker = db.get(Worker, self.worker_id)
            if worker is None:
                worker = Worker(id=self.worker_id, heartbeat_at=now)
                db.add(worker)
            worker.heartbeat_at, worker.status, worker.current_job_id = now, "busy" if job_id else "idle", job_id
            if job_id:
                values = {"lease_until": now + timedelta(seconds=self.settings.lease_seconds), "updated_at": now}
                if progress is not None:
                    values["progress"] = progress
                changed = db.execute(update(Job).where(Job.id == job_id, Job.status == "processing", Job.worker_id == self.worker_id).values(**values))
                if changed.rowcount != 1:
                    raise LostLease("Job ownership was lost; this process will not publish results.")
            db.commit()
        self.last_pulse = time.monotonic()

    def claim(self):
        self.heartbeat(force=True)
        now = utcnow()
        with self.sessions() as db:
            # A stale attempt is failed for explicit retry, never run twice automatically.
            stale = db.scalars(select(Job).where(Job.status == "processing", Job.lease_until < now).with_for_update(skip_locked=True)).all()
            for job in stale:
                job.status, job.error = "failed", "處理程序已中斷或失去心跳，請重新執行此分析。"
                job.worker_id, job.lease_until, job.updated_at = None, None, now
            job = db.scalar(select(Job).where(Job.status == "queued").order_by(Job.created_at).limit(1).with_for_update(skip_locked=True))
            if job is None:
                db.commit()
                return None
            job.status, job.progress, job.worker_id = "processing", 3, self.worker_id
            job.attempts += 1
            job.lease_until, job.updated_at = now + timedelta(seconds=self.settings.lease_seconds), now
            job.error = None
            job_id = job.id
            db.commit()  # Release queue locks before model loading / subprocess execution.
            return job_id

    def load(self, job_id: str) -> Job:
        with self.sessions() as db:
            job = db.get(Job, job_id)
            self.assert_owner(job)
            return job

    def _owned_job(self, db, attempt: Job, *, tracks=False) -> Job:
        query = select(Job).where(Job.id == attempt.id).with_for_update()
        if tracks:
            query = query.options(selectinload(Job.tracks))
        job = db.scalar(query)
        self.assert_owner(job)
        if job.attempts != attempt.attempts:
            raise LostLease("Attempt has been superseded")
        return job

    def publish_source(self, attempt: Job, source: Path, thumbnail: Path):
        with self.sessions.begin() as db:
            job = self._owned_job(db, attempt)
            job.source_browser_path = source.relative_to(self.settings.storage_root).as_posix()
            job.thumbnail_path = thumbnail.relative_to(self.settings.storage_root).as_posix()

    def publish(self, attempt: Job, result: dict, video: Path | None):
        root = self.settings.storage_root
        with self.sessions.begin() as db:
            job = self._owned_job(db, attempt, tracks=True)
            job.tracks = [Track(**track) for track in result["tracks"]]
            job.shrimp_count = len(job.tracks)
            for key in ("status", "water_label", "water_confidence", "avg_length_mm", "avg_width_mm",
                        "avg_weight_g", "processed_frames"):
                setattr(job, key, result[key])
            job.result_path = video.relative_to(root).as_posix() if video else None
            job.details = result["metadata"]
            job.artifacts = {key: path.relative_to(root).as_posix() for key, path in result["artifacts"].items()}
            job.progress, job.updated_at, job.lease_until, job.worker_id = 100, utcnow(), None, None

    def assert_owner(self, job):
        if job is None or job.status != "processing" or job.worker_id != self.worker_id:
            raise LostLease("Job ownership was lost")

    def fail(self, job_id, error):
        LOG.exception("Job %s failed: %s", job_id, error)
        # Logs remain private on disk. API error is useful without leaking paths / raw model tracebacks.
        reason = "分析執行失敗，請確認影片、模型及分析環境；詳細資訊在此工作的 analyzer.log / ffmpeg.log。"
        if isinstance(error, (TimeoutError, RetiredJobMode)):
            reason = str(error)
        elif isinstance(error, InvalidExport):
            reason = "分析結果格式不相容或資料不完整，請檢查分析程序的輸出。"
        elif isinstance(error, KeyboardInterrupt):
            reason = "處理程序已停止，請重新排程分析。"
        with self.sessions() as db:
            db.execute(update(Job).where(Job.id == job_id, Job.status == "processing", Job.worker_id == self.worker_id)
                       .values(status="failed", error=reason, updated_at=utcnow(), worker_id=None, lease_until=None))
            db.commit()

    def offline(self):
        with self.sessions() as db:
            db.execute(update(Worker).where(Worker.id == self.worker_id).values(status="offline", heartbeat_at=utcnow(), current_job_id=None))
            db.commit()
