"""Run TIDE's HTTP upload, CPU media pipeline and readback with an isolated test analyzer."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import platform
from statistics import median
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import perf_counter

import psutil
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]


@contextmanager
def memory_samples():
    """Sample combined resident memory for this process and its active children."""
    root = psutil.Process()
    stop = Event()
    samples = []

    def sample():
        while True:
            total = 0
            for process in [root, *root.children(recursive=True)]:
                try:
                    total += process.memory_info().rss
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            samples.append(total)
            if stop.wait(0.05):
                break

    monitor = Thread(target=sample, daemon=True)
    monitor.start()
    try:
        yield samples
    finally:
        stop.set()
        monitor.join()


def measure(client, worker, clip, expected_frames):
    with clip.open("rb") as video:
        submission = client.post("/api/jobs", files={"file": (clip.name, video, "video/mp4")})
    submission.raise_for_status()
    job_id = submission.json()["id"]
    if worker.claim() != job_id:
        raise RuntimeError("The isolated worker did not claim its upload")
    with memory_samples() as samples:
        started = perf_counter()
        worker.process(job_id)
        elapsed = perf_counter() - started
    response = client.get(f"/api/jobs/{job_id}")
    response.raise_for_status()
    detail = response.json()
    if (detail["status"], detail["processed_frames"], detail["shrimp_count"]) != ("completed", expected_frames, 2):
        raise RuntimeError(f"Unexpected worker result for {expected_frames} input frames")
    if client.get(detail["result_video_url"], headers={"Range": "bytes=0-31"}).status_code != 206:
        raise RuntimeError("Result video is not readable")
    return {"worker_seconds": round(elapsed, 4), "frames_per_second": round(expected_frames / elapsed, 2),
            "sampled_peak_rss_mib": round(max(samples) / 1024**2, 2)}


def benchmark(directory, args):
    from app.config import Settings
    from app.main import create_app
    from app.worker import QueueWorker
    from media_fixture import prepare_media

    settings = Settings(database_url=f"sqlite:///{(directory / 'test.sqlite').as_posix()}",
                        storage_root=directory / "storage", analyzer_root=directory,
                        analyzer_python=Path(sys.executable), cors_origins=(), trusted_hosts=("testserver",))
    clip = prepare_media(directory, seconds=args.seconds, fps=args.fps, size=args.size)
    with TestClient(create_app(settings)) as client:
        client.headers["X-Tide-CSRF"] = client.get("/api/session").json()["csrf_token"]
        worker = QueueWorker(settings)
        try:
            runs = [measure(client, worker, clip, args.seconds * args.fps) for _ in range(args.runs)]
        finally:
            worker.close()
    return {"workload": "synthetic-ffmpeg", "inference": False, "os": platform.system(),
            "python": platform.python_version(), "logical_cpus": os.cpu_count(),
            "seconds": args.seconds, "fps": args.fps, "size": args.size, "runs": runs,
            "median": {key: median(run[key] for run in runs) for key in runs[0]}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=5)
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--size", choices=["160x120", "640x360", "1280x720"], default="640x360")
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    if not (1 <= args.seconds <= 600 and 1 <= args.fps <= 60 and 1 <= args.runs <= 10):
        parser.error("Use 1-600 seconds, 1-60 fps and 1-10 runs")
    # Set these before importing the ASGI entry point. Never open the deployment database.
    os.environ.update(PYTHON_DOTENV_DISABLED="1", DATABASE_URL="sqlite:///:memory:",
                      TIDE_AI_PROVIDER="disabled", TIDE_AUTH_ENABLED="false")
    sys.path[:0] = [str(BACKEND), str(BACKEND / "tests")]
    with TemporaryDirectory(prefix="tide-benchmark-") as folder:
        report = benchmark(Path(folder), args)
    print(json.dumps(report))


if __name__ == "__main__":
    main()
