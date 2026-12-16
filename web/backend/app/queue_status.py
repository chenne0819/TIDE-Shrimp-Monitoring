"""Read-only operator probe. No migrations, heartbeat changes or recording identifiers."""
import argparse
from datetime import timedelta
import json

from sqlalchemy import case, func, select
from sqlalchemy.exc import SQLAlchemyError

from .config import Settings
from .database import Job, Worker, make_engine, utcnow
from .dates import aware


def snapshot(db, lease_seconds: int, max_wait: int | None = None):
    now = utcnow()
    live = Worker.heartbeat_at > now - timedelta(seconds=lease_seconds)
    workers = db.scalar(select(func.count()).select_from(Worker).where(Worker.status != "offline", live))
    counts = {key: 0 for key in ("queued", "processing", "completed", "failed", "stopped")}
    oldest = None
    expired = 0
    # Retry resets updated_at, so a newly requeued old recording starts at age zero.
    query = select(Job.status, func.count(), func.min(Job.updated_at),
                   func.count(case((Job.lease_until < now, 1)))).group_by(Job.status)
    for status, count, updated, stale in db.execute(query):
        counts[status] = count
        if status == "queued":
            oldest = max(0, int((now - aware(updated)).total_seconds()))
        if status == "processing":
            expired = stale
    issues = []
    if not workers:
        issues.append("no_live_worker")
    if expired:
        issues.append("expired_lease")
    if max_wait is not None and oldest is not None and oldest > max_wait:
        issues.append("queue_wait_exceeded")
    return {"status": "degraded" if issues else "ok", "issues": issues, "workers_online": workers,
            "jobs": counts, "expired_leases": expired, "oldest_queued_seconds": oldest}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-wait", type=int, help="Alert when a queued job waits longer than this many seconds")
    args = parser.parse_args(argv)
    if args.max_wait is not None and args.max_wait < 0:
        parser.error("--max-wait must be nonnegative")
    try:
        settings = Settings.from_env()
        engine = make_engine(settings.database_url)
        try:
            with engine.connect() as db:
                report = snapshot(db, settings.lease_seconds, args.max_wait)
        finally:
            engine.dispose()
    except (SQLAlchemyError, ValueError, OSError):
        print(json.dumps({"status": "unavailable", "issues": ["configuration_or_database"]}))
        return 2
    print(json.dumps(report))
    return int(bool(report["issues"]))


if __name__ == "__main__":
    raise SystemExit(main())
