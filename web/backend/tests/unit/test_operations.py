from dataclasses import replace
from datetime import timedelta
import json
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from app import queue_status
from app.config import Settings
from app.database import Job, Worker, utcnow
from app.jobs.pipeline import stage
from app.main import create_app
from app.worker import QueueWorker


def events(capsys):
    return [json.loads(line) for line in capsys.readouterr().err.splitlines() if line.startswith("{")]


def test_route_events_use_templates_and_omit_submitted_values(settings, capsys):
    with TestClient(create_app(replace(settings, event_log=True))) as client:
        job_id = str(uuid4())
        response = client.get(f"/api/jobs/{job_id}?pond=secret-pond",
                              headers={"Authorization": "Bearer secret-token"})
        assert response.status_code == 404
        assert client.get("/private-filename.mp4").status_code == 404
        assert client.get("/api/health").status_code == 200
    logs = events(capsys)
    assert [item["status"] for item in logs] == [404, 404, 200]
    assert [item["route"] for item in logs] == ["/api/jobs/{job_id}", "unmatched", "/api/health"]
    assert all(item["duration_ms"] >= 0 and item["complete"] for item in logs)
    for private in ("secret-pond", "private-filename", job_id, "secret-token"):
        assert private not in json.dumps(logs)


def test_events_opt_in_only(client, capsys, monkeypatch):
    assert client.get("/api/health").status_code == 200
    assert events(capsys) == []
    monkeypatch.setenv("TIDE_EVENT_LOG", "true")
    assert Settings.from_env().event_log
    monkeypatch.setenv("TIDE_EVENT_LOG", "invalid")
    with pytest.raises(ValueError, match="TIDE_EVENT_LOG"):
        Settings.from_env()


def test_stage_records_success_and_interruption_without_error_contents(settings, capsys):
    worker = QueueWorker(replace(settings, event_log=True))
    try:
        with worker.sessions.begin() as db:
            task = Job(id=str(uuid4()), recorded_at=utcnow(), filename="private-video.mp4",
                       source_path="private/path", pond="P1")
            db.add(task)
        assert worker.claim() == task.id
        attempt = worker.jobs.load(task.id)
        with stage(attempt, worker.jobs, "source", 8):
            pass
        with pytest.raises(RuntimeError, match="private"):
            with stage(attempt, worker.jobs, "inference", 20):
                raise RuntimeError("private log details")
        logs = events(capsys)
        assert [(item["stage"], item["outcome"]) for item in logs] == [
            ("source", "done"), ("inference", "interrupted")]
        assert all(item["job_id"] == task.id and item["attempt"] == 1 for item in logs)
        assert "private" not in json.dumps(logs)
    finally:
        worker.close()


def test_snapshot_is_read_only_and_counts_only_live_workers(client, monkeypatch):
    now = utcnow()
    monkeypatch.setattr(queue_status, "utcnow", lambda: now)
    sessions = client.app.state.sessions
    with sessions.begin() as db:
        for key, state, age in [("one", "busy", 1), ("two", "idle", 30), ("three", "offline", 0)]:
            db.add(Worker(id=key, status=state, heartbeat_at=now - timedelta(seconds=age)))
        for status in ["queued", "processing", "completed", "failed", "stopped"]:
            db.add(Job(id=str(uuid4()), recorded_at=now, filename="private.mp4", source_path="private",
                       pond="secret", status=status, created_at=now - timedelta(days=2),
                       updated_at=now - timedelta(seconds=120), lease_until=now - timedelta(seconds=1)))
    with sessions() as db:
        result = queue_status.snapshot(db, lease_seconds=30, max_wait=119)
        assert result["workers_online"] == 1 and result["expired_leases"] == 1
        assert result["oldest_queued_seconds"] == 120
        assert result["issues"] == ["expired_lease", "queue_wait_exceeded"]
        assert set(result["jobs"].values()) == {1}
        assert "secret" not in json.dumps(result) and "private" not in json.dumps(result)
        assert not db.new and not db.dirty and not db.deleted
        assert queue_status.snapshot(db, 30, 120)["issues"] == ["expired_lease"]
    with sessions() as db:
        assert db.query(Job).filter_by(status="processing").count() == 1


def test_queue_probe_exit_codes_and_sanitized_errors(client, settings, monkeypatch, capsys):
    monkeypatch.setattr(queue_status.Settings, "from_env", lambda: settings)
    assert queue_status.main([]) == 1
    offline = json.loads(capsys.readouterr().out)
    assert offline["issues"] == ["no_live_worker"] and offline["oldest_queued_seconds"] is None
    with client.app.state.sessions.begin() as db:
        db.add(Worker(id="online", status="idle", heartbeat_at=utcnow()))
    assert queue_status.main(["--max-wait", "30"]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ok"
    monkeypatch.setattr(queue_status.Settings, "from_env",
                        lambda: SimpleNamespace(database_url="invalid://secret-password"))
    assert queue_status.main([]) == 2
    output = capsys.readouterr().out
    assert json.loads(output)["status"] == "unavailable" and "secret" not in output
    with pytest.raises(SystemExit) as exc:
        queue_status.main(["--max-wait", "-1"])
    assert exc.value.code == 2
