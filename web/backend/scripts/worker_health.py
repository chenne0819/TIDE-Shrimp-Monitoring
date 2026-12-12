"""Compose health probe for this container's queue worker."""
from datetime import timedelta
import socket

from sqlalchemy import select

from app.config import Settings
from app.database import Worker, make_engine, utcnow


def main():
    settings = Settings.from_env()
    engine = make_engine(settings.database_url)
    try:
        with engine.connect() as db:
            online = db.scalar(select(Worker.id).where(
                Worker.id.startswith(socket.gethostname() + "-", autoescape=True),
                Worker.status != "offline",
                Worker.heartbeat_at > utcnow() - timedelta(seconds=settings.lease_seconds),
            ).limit(1))
        return 0 if online else 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
