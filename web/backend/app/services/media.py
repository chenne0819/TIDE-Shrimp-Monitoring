from fastapi import HTTPException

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
