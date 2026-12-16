"""Disposable media for PostgreSQL integration tests and the Playwright servers."""
from pathlib import Path
import shutil
import subprocess

import imageio_ffmpeg


def prepare_media(directory: Path) -> Path:
    module = directory / "general_track"
    module.mkdir()
    (module / "__init__.py").touch()
    shutil.copyfile(Path(__file__).resolve().parents[3] / "tracking/general_track/config.toml", module / "config.toml")
    shutil.copyfile(Path(__file__).with_name("analysis_stub.py"), module / "run_track.py")
    clip = directory / "sample.mp4"
    subprocess.run([
        imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-f", "lavfi", "-i",
        "color=blue:size=160x120:rate=4:duration=1", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip),
    ], check=True, timeout=30)
    return clip
