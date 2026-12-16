"""Only completed *.ready deliveries can create jobs. Retain the original files."""
import hashlib
import json
import logging
from pathlib import Path

from sqlalchemy import select

from ..config import Settings
from ..database import Job
from ..storage import VIDEO_EXTENSIONS
from .intake import JobFields, store_video

LOG = logging.getLogger("tide.worker")


def _ingest(settings: Settings, sessions, source: Path) -> bool:
    metadata_path = source.with_suffix(".json")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.is_file() else {}
    # Older camera integrations send numbered ponds as JSON numbers.
    if isinstance(metadata, dict) and type(metadata.get("pond")) in (int, float):
        metadata["pond"] = str(metadata["pond"])
    # Form fields arrive as strings, JSON frame limits must already be integers.
    fields = JobFields.model_validate(metadata, strict=True, extra="ignore")
    stat = source.stat()
    if not 0 < stat.st_size <= settings.max_upload_bytes:
        raise ValueError("Inbox video is empty or too large")
    key = hashlib.sha256(f"{source.resolve()}|{stat.st_size}|{stat.st_mtime_ns}".encode()).hexdigest()
    with sessions() as db:
        if db.scalar(select(Job.id).where(Job.ingest_key == key)):
            return False

    def verify_source():
        current = source.stat()
        if current.st_size != stat.st_size or current.st_mtime_ns != stat.st_mtime_ns:
            raise ValueError("Inbox video changed after ready marker")

    with source.open("rb") as reader:
        store_video(sessions, settings, fields, source.name, reader, ingest_key=key, verify_source=verify_source)
    return True


def ingest_inbox(settings: Settings, sessions, inbox: Path) -> int:
    inbox.mkdir(parents=True, exist_ok=True)
    ingested = 0
    for marker in sorted(inbox.glob("*.ready")):
        source = marker.with_suffix("")
        if source.suffix.lower() not in VIDEO_EXTENSIONS or not source.is_file():
            continue
        error_file = marker.with_suffix(".error.txt")
        try:
            created = _ingest(settings, sessions, source)
            # A failed rename may be retried without removing or duplicating a committed job.
            marker.replace(marker.with_suffix(".ingested"))
            ingested += int(created)
        except Exception as exc:
            LOG.warning("Inbox entry %s was not ingested: %s", marker.name, exc)
            try:
                error_file.write_text(str(exc), encoding="utf-8")
            except OSError:
                LOG.warning("Cannot write the error file for %s", marker.name, exc_info=True)
        else:
            try:
                error_file.unlink(missing_ok=True)
            except OSError:
                LOG.warning("Cannot clear the error file for %s", marker.name, exc_info=True)
    return ingested
