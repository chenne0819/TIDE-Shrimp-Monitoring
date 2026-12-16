from pathlib import Path
import re

from fastapi import HTTPException
from starlette.responses import StreamingResponse

from ..storage import ARTIFACT_NAMES, safe_path


def video_path(job, storage_root, kind):
    relative = job.source_browser_path if kind == "source" else job.result_path
    if not relative:
        raise HTTPException(404, "影片尚未準備完成")
    return safe_path(storage_root, relative)


def thumbnail_path(job, storage_root):
    if not job.thumbnail_path:
        raise HTTPException(404, "縮圖尚未準備完成")
    path = safe_path(storage_root, job.thumbnail_path)
    if not path.is_file():
        raise HTTPException(404, "找不到縮圖")
    return path


def artifact_path(job, storage_root, kind):
    if kind not in ARTIFACT_NAMES or kind not in job.artifacts:
        raise HTTPException(404, "找不到此匯出檔案")
    path = safe_path(storage_root, job.artifacts[kind])
    if not path.is_file() or path.suffix not in {".csv", ".json"}:
        raise HTTPException(404, "找不到此匯出檔案")
    return path


def video_response(path: Path, range_header: str | None, head: bool = False):
    if not path.is_file():
        raise HTTPException(404, "影片尚未準備完成")
    size = path.stat().st_size
    start, end = 0, max(size - 1, 0)
    status = 200
    headers = {"Accept-Ranges": "bytes", "Cache-Control": "private, max-age=60"}
    if range_header:
        # Bound ASCII numeric fields before conversion (including huge suffix values).
        match = re.fullmatch(r"bytes=([0-9]{0,20})-([0-9]{0,20})", range_header.strip()) if len(range_header) <= 48 else None
        if not match or not any(match.groups()) or size == 0:
            raise HTTPException(416, "無法使用此影片範圍", headers={"Content-Range": f"bytes */{size}"})
        left, right = match.groups()
        if left:
            start, end = int(left), min(int(right), size - 1) if right else size - 1
        else:
            suffix = int(right)
            start, end = max(0, size - suffix), size - 1
            if suffix == 0:
                start = size
        if start >= size or start > end:
            raise HTTPException(416, "無法使用此影片範圍", headers={"Content-Range": f"bytes */{size}"})
        status = 206
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    length = end - start + 1 if size else 0
    headers["Content-Length"] = str(length)

    def chunks():
        if head:
            return
        with path.open("rb") as handle:
            handle.seek(start)
            remaining = length
            while remaining:
                chunk = handle.read(min(1024 * 1024, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    return StreamingResponse(chunks(), status_code=status, media_type="video/mp4", headers=headers)
