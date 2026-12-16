"""Storage paths shared by ingestion, processing and retrieval."""
from pathlib import Path
import re

from .dates import TAIPEI, aware, day_bounds, parse_recorded_at

# Preserve the original date helper imports for callers outside the backend.
__all__ = ["ARTIFACT_NAMES", "VIDEO_EXTENSIONS", "safe_path", "clean_filename",
           "TAIPEI", "aware", "day_bounds", "parse_recorded_at"]

VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi", ".mkv", ".webm", ".m4v"}
ARTIFACT_NAMES = {
    "tracks": "個體量測 CSV", "detections": "逐幀偵測 CSV",
    "water": "水質結果 CSV", "monitoring": "監測設定 JSON", "summary": "影片摘要 CSV",
}


def safe_path(root: Path, relative: str) -> Path:
    resolved = (root / relative).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ValueError("Storage path is outside configured root")
    return resolved


def clean_filename(value: str) -> str:
    # Both slash styles are stripped even when running on a different platform.
    name = value.replace("\\", "/").rsplit("/", 1)[-1]
    return re.sub(r"[\x00-\x1f\x7f]", "", name)[:255] or "upload.mp4"
