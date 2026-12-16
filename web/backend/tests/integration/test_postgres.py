from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import select, text

from app.database import Job, Track, init_database, make_engine, make_session_factory, utcnow
from app.worker import LostLease
from migrations.versions.v0001_initial import metadata as legacy


def enqueue(client):
    response = client.post("/api/jobs", files={"file": ("clip.mp4", b"queued")})
    assert response.status_code == 202
    return response.json()["id"]


def test_upgrade_preserves_legacy_tracks(settings):
    engine = make_engine(settings.database_url)
    try:
        legacy.create_all(engine)
        sessions = make_session_factory(engine)
        with sessions.begin() as db:
            job = Job(id="legacy", filename="a.mp4", recorded_at=utcnow(), source_path="a", pond="A",
                      status="completed", mode="predict")
            job.tracks = [Track(track_id="1", length_mm=80)]
            db.add(job)
        init_database(engine)
        init_database(engine)
        with sessions() as db:
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == "0003"
            assert db.get(Job, "legacy").tracks[0].length_mm == 80
    finally:
        engine.dispose()


def test_two_workers_race_for_one_job(client, worker, other_worker):
    def claim(w):
        ready.wait(timeout=10)
        return w.claim()

    with ThreadPoolExecutor(max_workers=2) as pool:
        for _ in range(5):
            job_id = enqueue(client)
            ready = Barrier(2)
            results = list(pool.map(claim, (worker, other_worker)))
            assert results.count(job_id) == results.count(None) == 1
            with worker.sessions() as db:
                assert db.get(Job, job_id).attempts == 1


def test_legacy_nonfinite_values_do_not_enter_postgres_aggregates(client):
    job_id = str(uuid4())
    with client.app.state.sessions.begin() as db:
        db.add(Job(id=job_id, filename="old.mp4", source_path="old.mp4", recorded_at=utcnow(),
                   status="completed", pond="A", shrimp_count=3, avg_length_mm=40, tracks=[
                       Track(track_id="a", length_mm=80, width_mm=12, weight_g=float("-inf")),
                       Track(track_id="b", length_mm=0, width_mm=float("nan"), weight_g=3),
                       Track(track_id="c", length_mm=float("inf"), width_mm=-2, weight_g=0),
                   ]))
    overview = client.get("/api/overview").json()
    detail = client.get(f"/api/jobs/{job_id}").json()
    for item in [detail, client.get("/api/jobs").json()["items"][0], overview["summary"],
                 overview["daily"][0], overview["recent_jobs"][0]]:
        assert item["shrimp_count"] == 3
        assert (item["avg_length_mm"], item["avg_width_mm"], item["avg_weight_g"]) == (80, 12, 3)
    with client.app.state.sessions() as db:
        assert db.get(Job, job_id).avg_length_mm == 40


def test_held_row_skipped_and_stale_attempt_cannot_write(client, worker, other_worker):
    first, second = enqueue(client), enqueue(client)
    with worker.sessions() as db:
        db.scalar(select(Job).filter_by(id=first).with_for_update())
        assert other_worker.claim() == second
    assert worker.claim() == first
    attempt = worker.jobs.load(first)
    with worker.sessions.begin() as db:
        db.get(Job, first).lease_until = utcnow() - timedelta(seconds=1)
    assert other_worker.claim() is None
    assert client.get(f"/api/jobs/{first}").json()["status"] == "failed"
    assert client.post(f"/api/jobs/{first}/retry").status_code == 202
    assert other_worker.claim() == first
    with pytest.raises(LostLease):
        worker.heartbeat(first, force=True)
    with pytest.raises(LostLease):
        worker.jobs.publish(attempt, {}, None)
    with pytest.raises(LostLease):
        worker.jobs.publish_source(attempt, worker.settings.storage_root, worker.settings.storage_root)
    worker.fail(first, RuntimeError("stale"))
    with worker.sessions() as db:
        job = db.get(Job, first)
        assert job.status == "processing" and job.worker_id == other_worker.worker_id
        assert job.attempts == 2 and not job.tracks and not job.artifacts
