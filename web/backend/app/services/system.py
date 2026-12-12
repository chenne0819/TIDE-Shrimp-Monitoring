from datetime import timedelta

from sqlalchemy import select, text

from ..database import Worker, utcnow
from ..storage import aware


def worker_status(db, lease_seconds):
    db.execute(text("SELECT 1"))
    latest = db.scalar(select(Worker).where(Worker.status != "offline").order_by(Worker.heartbeat_at.desc()).limit(1))
    if latest and aware(latest.heartbeat_at) > utcnow() - timedelta(seconds=lease_seconds):
        return "online"
    return "offline"
