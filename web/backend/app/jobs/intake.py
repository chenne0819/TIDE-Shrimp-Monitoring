"""Shared validation and commit boundary for HTTP uploads and inbox files."""
from collections.abc import Callable
from pathlib import Path
import shutil
from threading import Event
from typing import BinaryIO, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..config import Settings
from ..database import Job
from ..dates import parse_recorded_at
from ..storage import VIDEO_EXTENSIONS, clean_filename

POND_ERROR = "池別需為 1 至 80 字元"


class JobFields(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pond: str = "A-01"
    recorded_at: str | None = None
    mode: Literal["general", "head_tail"] = "general"
    water_policy: Literal["stop", "report"] = "report"
    max_frames: int | None = Field(default=None, gt=0, le=2_147_483_647)

    @field_validator("pond")
    @classmethod
    def validate_pond(cls, value: str) -> str:
        pond = value.strip()
        if not 1 <= len(pond) <= 80 or any(ord(char) < 32 for char in pond):
            raise ValueError(POND_ERROR)
        return pond


class InvalidSubmission(ValueError):
    pass


class UnsupportedVideo(InvalidSubmission):
    pass


class UploadTooLarge(InvalidSubmission):
    pass


def store_video(sessions, settings: Settings, fields: JobFields, filename: str, reader: BinaryIO, *,
                cancelled: Event | None = None, ingest_key: str | None = None,
                verify_source: Callable[[], None] | None = None) -> Job | None:
    """Copy only validated submissions. The caller owns the input stream."""
    try:
        recorded_at = parse_recorded_at(fields.recorded_at)
    except ValueError as exc:
        raise InvalidSubmission(str(exc)) from exc
    filename = clean_filename(filename)
    suffix = Path(filename).suffix.lower()
    if suffix not in VIDEO_EXTENSIONS:
        raise UnsupportedVideo("支援 MP4、MOV、AVI、MKV、M4V、WEBM 影片")
    job_id = str(uuid4())
    directory = settings.storage_root / "jobs" / job_id
    directory.mkdir(parents=True)
    path = directory / f"original{suffix}"
    committed = False
    try:
        size = 0
        with path.open("wb") as target:
            while chunk := reader.read(1024 * 1024):
                if cancelled is not None and cancelled.is_set():
                    return None
                size += len(chunk)
                if size > settings.max_upload_bytes:
                    raise UploadTooLarge("影片超過上傳大小限制")
                target.write(chunk)
        if cancelled is not None and cancelled.is_set():
            return None
        if not size:
            raise InvalidSubmission("影片是空檔案")
        if verify_source:
            verify_source()
        job = Job(id=job_id, filename=filename, pond=fields.pond, recorded_at=recorded_at,
                  mode=fields.mode, water_policy=fields.water_policy, max_frames=fields.max_frames,
                  source_path=path.relative_to(settings.storage_root).as_posix(), ingest_key=ingest_key)
        with sessions() as db:
            db.add(job)
            db.commit()
            committed = True
            return job
    finally:
        if not committed:
            shutil.rmtree(directory, ignore_errors=True)
