"""Response contracts. Timestamp strings retain the offset emitted by storage.aware."""
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, SecretStr


Timestamp = Annotated[str, Field(json_schema_extra={"format": "date-time"})]
JobStatus = Literal["queued", "processing", "completed", "stopped", "failed"]


class Health(BaseModel):
    status: Literal["ok"]
    database: Literal["connected"]
    worker: Literal["online", "offline"]


class HealthUnavailable(BaseModel):
    status: Literal["unavailable"]
    database: Literal["disconnected"]
    worker: Literal["unknown"]


class Account(BaseModel):
    username: str


class Login(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: SecretStr = Field(min_length=1, max_length=1024)


class LocalSession(BaseModel):
    csrf_token: str
    max_upload_bytes: int
    auth_enabled: bool
    user: Account | None = None


class JobResponse(BaseModel):
    id: str
    filename: str
    pond: str
    recorded_at: Timestamp
    created_at: Timestamp
    status: JobStatus
    progress: int
    mode: Literal["general", "head_tail", "predict"]
    water_label: Literal["clear", "turbid"] | None
    water_confidence: float | None
    shrimp_count: int
    avg_length_mm: float | None
    avg_width_mm: float | None
    avg_weight_g: float | None
    source_video_url: str | None
    result_video_url: str | None
    thumbnail_url: str | None
    error: str | None
    processed_frames: int


class TrackResponse(BaseModel):
    track_id: str
    label: Literal["Male", "Female", "Unknown"]
    observations: int
    length_mm: float | None
    width_mm: float | None
    weight_g: float | None


class Artifact(BaseModel):
    kind: str
    label: str
    url: str


class JobDetail(JobResponse):
    tracks: list[TrackResponse]
    metadata: dict[str, Any]
    artifacts: list[Artifact]


class JobList(BaseModel):
    items: list[JobResponse]
    total: int


class Measurements(BaseModel):
    shrimp_count: int
    avg_length_mm: float | None
    avg_width_mm: float | None
    avg_weight_g: float | None
    clear_count: int
    turbid_count: int


class Summary(Measurements):
    jobs_total: int
    completed: int
    processing: int


class Daily(Measurements):
    date: Annotated[str, Field(json_schema_extra={"format": "date"})]
    videos: int


class Bucket(BaseModel):
    label: str
    count: int


class Distributions(BaseModel):
    length: list[Bucket]
    width: list[Bucket]
    weight: list[Bucket]


class SexCounts(BaseModel):
    male: int
    female: int
    unknown: int


class Overview(BaseModel):
    summary: Summary
    daily: list[Daily]
    distributions: Distributions
    sex: SexCounts
    recent_jobs: list[JobResponse]
    available_ponds: list[str]
