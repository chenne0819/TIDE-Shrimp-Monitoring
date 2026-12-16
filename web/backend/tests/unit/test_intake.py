import json
from pathlib import Path

import pytest

from app.database import Job
from app.worker import ingest_inbox


def delivery(root, fields):
    source = root / "inbox.mp4"
    source.write_bytes(b"video")
    source.with_suffix(".json").write_text(json.dumps(fields), encoding="utf-8")
    marker = root / "inbox.mp4.ready"
    marker.touch()
    return marker


@pytest.mark.parametrize("fields", [
    {"pond": "A\tB"}, {"pond": "  "}, {"pond": "a" * 81}, {"mode": "predict"},
    {"max_frames": 2_147_483_648}, {"max_frames": 0}, {"water_policy": "invalid"},
    {"recorded_at": "2026-12-01T00:00:00"},
])
def test_invalid_metadata_rejected_by_both_entries_before_copy(client, settings, tmp_path, fields):
    marker = delivery(tmp_path, fields)
    response = client.post("/api/jobs", files={"file": ("a.mp4", b"video")}, data=fields)
    assert response.status_code == 422
    if "pond" in fields:
        assert response.json()["detail"] == "池別需為 1 至 80 字元"
    assert ingest_inbox(settings, client.app.state.sessions, tmp_path) == 0
    assert marker.exists() and marker.with_suffix(".error.txt").is_file()
    assert not (settings.storage_root / "jobs").exists()
    assert client.get("/api/jobs").json()["total"] == 0


@pytest.mark.parametrize("limit", [True, "8", 1.5])
def test_json_frame_limit_must_be_integer(client, settings, tmp_path, limit):
    delivery(tmp_path, {"max_frames": limit})
    assert ingest_inbox(settings, client.app.state.sessions, tmp_path) == 0
    assert not (settings.storage_root / "jobs").exists()


def test_numeric_pond_from_legacy_inbox_matches_http_form(client, settings, tmp_path):
    delivery(tmp_path, {"pond": 12, "camera": "existing extra field"})
    assert ingest_inbox(settings, client.app.state.sessions, tmp_path) == 1
    response = client.post("/api/jobs", files={"file": ("a.mp4", b"video")}, data={"pond": "12"})
    assert response.status_code == 202
    assert [job["pond"] for job in client.get("/api/jobs").json()["items"]] == ["12", "12"]


def test_marker_failure_does_not_remove_or_requeue_committed_job(client, settings, tmp_path, monkeypatch):
    fields = {"pond": " B-02 ", "max_frames": 8, "recorded_at": "2026-09-20", "mode": "head_tail"}
    marker = delivery(tmp_path, fields)
    sessions = client.app.state.sessions
    with monkeypatch.context() as patch:
        def locked(*_):
            raise PermissionError("locked")
        patch.setattr(Path, "replace", locked)
        assert ingest_inbox(settings, sessions, tmp_path) == 0
    assert marker.exists() and ingest_inbox(settings, sessions, tmp_path) == 0
    assert marker.with_suffix(".ingested").exists()
    with sessions() as db:
        job = db.query(Job).one()
        assert job.pond == "B-02" and job.max_frames == 8 and job.mode == "head_tail"
        assert (settings.storage_root / job.source_path).read_bytes() == b"video"


def test_inbox_source_changed_during_copy_is_rejected_and_can_be_delivered_again(client, settings, tmp_path, monkeypatch):
    from app.jobs import inbox

    marker = delivery(tmp_path, {})
    sessions = client.app.state.sessions
    original = inbox.store_video

    def append_after_stat(*args, **kwargs):
        with marker.with_suffix("").open("ab") as source:
            source.write(b"-updated")
        return original(*args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(inbox, "store_video", append_after_stat)
        assert inbox.ingest_inbox(settings, sessions, tmp_path) == 0
    assert marker.exists()
    assert not list((settings.storage_root / "jobs").iterdir())
    assert client.get("/api/jobs").json()["total"] == 0
    assert inbox.ingest_inbox(settings, sessions, tmp_path) == 1
    assert not marker.with_suffix(".error.txt").exists()
    assert client.get("/api/jobs").json()["total"] == 1
