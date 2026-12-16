"""Child-process supervision and ffmpeg operations for a single job attempt."""
import os
from pathlib import Path
import subprocess
import time

import imageio_ffmpeg


def run_command(command, job_id, log_path: Path, *, heartbeat, timeout: int, cwd=None):
    log_path.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env.update({"PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8", "MPLBACKEND": "Agg"})
    started = time.monotonic()
    with log_path.open("wb") as log:
        child = subprocess.Popen([str(part) for part in command], cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, shell=False)
        try:
            while child.poll() is None:
                heartbeat(job_id)
                if time.monotonic() - started > timeout:
                    raise TimeoutError("影片處理超過設定的最長時間")
                time.sleep(0.25)
            if child.returncode:
                with log_path.open("rb") as handle:
                    handle.seek(max(0, log_path.stat().st_size - 6000))
                    tail = handle.read().decode("utf-8", errors="replace")
                raise RuntimeError(f"Subprocess exited with code {child.returncode}. Log: {log_path.name}\n{tail}")
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


def transcode(run, source: Path, destination: Path, job_id: str, log_path: Path):
    command = [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-y", "-i", source, "-map", "0:v:0",
               "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
               "-pix_fmt", "yuv420p", "-an", "-movflags", "+faststart", "-progress", "pipe:1", destination]
    run(command, job_id, log_path)
    frames = 0
    with log_path.open(encoding="utf-8", errors="replace") as log:
        for line in log:
            if line.startswith("frame=") and line[6:].strip().isdigit():
                frames = max(frames, int(line[6:].strip()))
    if not destination.is_file() or destination.stat().st_size == 0 or frames == 0:
        raise RuntimeError("影片沒有可解碼的影格")
    return frames


def make_thumbnail(run, source: Path, destination: Path, job_id: str, log_path: Path):
    run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-y", "-i", source,
         "-frames:v", "1", "-vf", "scale=640:-2", "-q:v", "3", destination], job_id, log_path)
