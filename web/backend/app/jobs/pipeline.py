"""Run one claimed job. The lifecycle owns all database transactions."""
from contextlib import contextmanager
import json
import logging
from pathlib import Path
from time import monotonic
from uuid import uuid4

from ..analyzer_config import MODULES, RETIRED_MODE_MESSAGE, write_job_config
from ..config import Settings
from ..database import Job
from ..results import read_results
from ..storage import safe_path
from ..telemetry import emit
from .lifecycle import JobLifecycle, RetiredJobMode
from .media import make_thumbnail

LOG = logging.getLogger("tide.worker")


@contextmanager
def stage(job: Job, jobs: JobLifecycle, name: str, progress: int):
    jobs.heartbeat(job.id, progress, force=True)
    started = monotonic()
    outcome = "interrupted"
    try:
        yield
        outcome = "done"
    finally:
        if jobs.settings.event_log:
            emit("worker.stage", started, job_id=job.id, attempt=job.attempts, stage=name, outcome=outcome)
        else:
            LOG.info("job=%s attempt=%d stage=%s outcome=%s seconds=%.3f",
                     job.id, job.attempts, name, outcome, monotonic() - started)


def run_analysis(job_id: str, settings: Settings, jobs: JobLifecycle, run, transcode):
    job = jobs.load(job_id)
    module = MODULES.get(job.mode)
    if module is None:
        raise RetiredJobMode(RETIRED_MODE_MESSAGE)
    if not settings.analyzer_root.is_dir() or not settings.analyzer_python.is_file():
        raise RuntimeError("找不到分析專案或 Python，請設定 ANALYZER_ROOT / ANALYZER_PYTHON。")

    root = settings.storage_root
    source = safe_path(root, job.source_path)
    attempt = root / "jobs" / job_id / f"attempt-{job.attempts}-{uuid4().hex[:8]}"
    attempt.mkdir(parents=True)
    with stage(job, jobs, "source", 8):
        if not job.source_browser_path or not safe_path(root, job.source_browser_path).is_file():
            browser = attempt / "source.mp4"
            thumbnail = attempt / "thumbnail.jpg"
            transcode(source, browser, job_id, attempt / "source-ffmpeg.log")
            make_thumbnail(run, browser, thumbnail, job_id, attempt / "thumbnail.log")
            jobs.publish_source(job, browser, thumbnail)

    output = attempt / "analysis"
    with stage(job, jobs, "inference", 20):
        config, analysis_settings = write_job_config(
            settings.analyzer_root, source, output, attempt / "analyzer.toml",
            water_policy=job.water_policy, max_frames=job.max_frames,
        )
        run([settings.analyzer_python, "-m", module, "--config", config],
            job_id, attempt / "analyzer.log", cwd=settings.analyzer_root)

    with stage(job, jobs, "import", 85):
        result = read_results(output)
        video = None
        if result["status"] != "stopped":
            if not result["video"]:
                raise RuntimeError("分析完成但沒有輸出影片")
            video = attempt / "result.mp4"
            frames = transcode(result["video"], video, job_id, attempt / "result-ffmpeg.log")
            result["processed_frames"] = result["processed_frames"] or frames
        write_public_metadata(job, result, analysis_settings, attempt / "monitoring.json")
        jobs.publish(job, result, video)
    LOG.info("Finished job %s (%s)", job_id, result["status"])


def write_public_metadata(job: Job, result: dict, analysis_settings: dict, destination: Path):
    result["metadata"].update({
        "mode": job.mode, "max_frames": job.max_frames, "water_policy": job.water_policy,
        "analysis_settings": analysis_settings,
        "progress_note": "進度表示處理階段，並非已分析影格百分比。",
    })
    destination.write_text(json.dumps(result["metadata"], ensure_ascii=False, indent=2), encoding="utf-8")
    result["artifacts"]["monitoring"] = destination
