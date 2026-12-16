"""Seed the isolated test server or run one worker against its temporary database."""
from datetime import timedelta
import os
from pathlib import Path
import sys
from uuid import uuid4

import uvicorn


def main():
    data = Path(os.environ["TIDE_E2E_DATA"]).resolve()
    # Exclusive creation prevents accidentally adopting an existing database.
    database = data / "e2e.sqlite"
    worker = sys.argv[1:] == ["--worker"]
    if worker:
        if not database.is_file():
            raise RuntimeError("Missing E2E database")
    else:
        database.touch(exist_ok=False)
    protected = os.environ["TIDE_E2E_MODE"] == "login"
    os.environ.update(
        PYTHON_DOTENV_DISABLED="1", DATABASE_URL=f"sqlite:///{database.as_posix()}",
        STORAGE_ROOT=str(data / "storage"), TRUSTED_HOSTS="127.0.0.1",
        CORS_ORIGINS=f"http://127.0.0.1:{os.environ['TIDE_E2E_WEB_PORT']}",
        TIDE_AUTH_ENABLED=str(protected).lower(), TIDE_AUTH_COOKIE_SECURE="false",
        TIDE_AUTH_SESSION_HOURS="12", TIDE_AI_PROVIDER="disabled",
        ANALYZER_ROOT=str(data), ANALYZER_PYTHON=sys.executable,
    )
    backend = Path(__file__).resolve().parents[2] / "backend"
    sys.path.insert(0, str(backend))
    if worker:
        from app.worker import main as run_worker
        sys.argv[1:] = ["--once"]
        run_worker()
        return

    sys.path.insert(0, str(backend / "tests"))
    from media_fixture import prepare_media
    from app.database import Job, Track, User, init_database, utcnow
    from app.main import app
    from app.services.auth import hash_password

    prepare_media(data)
    init_database(app.state.engine)
    now = utcnow()
    with app.state.sessions.begin() as db:
        for i, (filename, pond, mode, status) in enumerate([
            ("completed.mp4", "北池", "general", "completed"),
            ("failed.mp4", "南池", "general", "failed"),
            ("retired.mp4", "南池", "predict", "failed"),
        ]):
            job = Job(id=str(uuid4()), filename=filename, pond=pond, mode=mode, status=status,
                      recorded_at=now - timedelta(days=i), source_path=filename)
            if status == "completed":
                job.progress = 100
                job.shrimp_count = 3
                job.details = {"analysis_settings": {"max_frames": 24}}
                job.tracks = [Track(track_id=str(n), label=sex, observations=4, length_mm=41.5)
                              for n, sex in enumerate(("Male", "Female", "Unknown"), 1)]
                artifact = Path("jobs") / job.id / "tracks.csv"
                export = data / "storage" / artifact
                export.parent.mkdir(parents=True)
                export.write_text("track_id,sex\n" + "".join(f"{t.track_id},{t.label}\n" for t in job.tracks),
                                  encoding="utf-8", newline="\n")
                job.artifacts = {"tracks": artifact.as_posix()}
            db.add(job)
        if protected:
            db.add(User(username="observer", password_hash=hash_password("fixture-password")))
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ["TIDE_E2E_API_PORT"]), access_log=False)


if __name__ == "__main__":
    main()
