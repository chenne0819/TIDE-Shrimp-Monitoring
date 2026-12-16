"""Durable queue worker: python -m app.worker [--once] [--inbox PATH]."""
import argparse
import logging
import os
from pathlib import Path
import socket
import time
from uuid import uuid4

from .config import Settings, app_path
from .database import init_database, make_engine, make_session_factory
from .jobs import media
from .jobs.inbox import ingest_inbox
from .jobs.lifecycle import JobLifecycle, LostLease, RetiredJobMode
from .jobs.pipeline import run_analysis

__all__ = ["QueueWorker", "LostLease", "RetiredJobMode", "ingest_inbox"]
LOG = logging.getLogger("tide.worker")


class QueueWorker:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.engine = make_engine(settings.database_url)
        self.sessions = make_session_factory(self.engine)
        self.worker_id = f"{socket.gethostname()}-{os.getpid()}-{uuid4().hex[:8]}"[:100]
        self.jobs = JobLifecycle(self.sessions, settings, self.worker_id)
        init_database(self.engine)
        settings.storage_root.mkdir(parents=True, exist_ok=True)

    def claim(self):
        return self.jobs.claim()

    def heartbeat(self, job_id: str | None = None, progress: int | None = None, force=False):
        self.jobs.heartbeat(job_id, progress, force)

    def command(self, command, job_id, log_path, *, cwd=None, timeout=None):
        media.run_command(command, job_id, log_path, heartbeat=self.heartbeat, cwd=cwd,
                          timeout=timeout or self.settings.analyzer_timeout_seconds)

    def transcode(self, source: Path, destination: Path, job_id: str, log_path: Path):
        return media.transcode(self.command, source, destination, job_id, log_path)

    def process(self, job_id):
        try:
            run_analysis(job_id, self.settings, self.jobs, self.command, self.transcode)
        except LostLease:
            LOG.warning("Lost ownership of %s, discarding attempt", job_id)
        except BaseException as exc:
            self.fail(job_id, exc)
            if isinstance(exc, (KeyboardInterrupt, SystemExit)):
                raise
        finally:
            self.heartbeat(force=True)

    def fail(self, job_id, error):
        self.jobs.fail(job_id, error)

    def close(self):
        try:
            self.jobs.offline()
        finally:
            self.engine.dispose()


def main():
    parser = argparse.ArgumentParser(description="蝦況 TIDE durable video worker")
    parser.add_argument("--once", action="store_true", help="Scan inbox and process at most one queued job, then exit")
    parser.add_argument("--inbox", help="Watch a directory using video.mp4.ready markers; relative to app root")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = Settings.from_env()
    worker = QueueWorker(settings)
    inbox = app_path(args.inbox) if args.inbox else settings.storage_root / "inbox"
    try:
        while True:
            ingest_inbox(settings, worker.sessions, inbox)
            job_id = worker.claim()
            if job_id:
                worker.process(job_id)
            if args.once:
                break
            if not job_id:
                time.sleep(settings.poll_seconds)
    except KeyboardInterrupt:
        LOG.info("Worker stopped")
    finally:
        worker.close()


if __name__ == "__main__":
    main()
