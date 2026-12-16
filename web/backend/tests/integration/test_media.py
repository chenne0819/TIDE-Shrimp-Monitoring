"""HTTP → real queue, ffmpeg and child process → persisted media and analytics."""
from app.assistant.analytics import build_board
from media_fixture import prepare_media


def submit(client, settings, policy="report"):
    clip = prepare_media(settings.analyzer_root)
    response = client.post("/api/jobs", files={"file": (clip.name, clip.read_bytes(), "video/mp4")},
                           data={"pond": "A", "recorded_at": "2026-09-20", "water_policy": policy})
    assert response.status_code == 202
    return response.json()["id"]


def run(client, worker, job_id):
    assert worker.claim() == job_id
    worker.process(job_id)
    return client.get(f"/api/jobs/{job_id}").json()


def test_upload_results_and_statistics(client, settings, worker):
    job_id = submit(client, settings)
    detail = run(client, worker, job_id)
    assert detail["status"] == "completed" and detail["processed_frames"] == 4
    assert detail["shrimp_count"] == 2 and detail["avg_length_mm"] == 80
    assert detail["avg_width_mm"] == 11 and detail["avg_weight_g"] == 3.5
    for key in ("source_video_url", "result_video_url"):
        response = client.get(detail[key], headers={"Range": "bytes=0-31"})
        assert response.status_code == 206 and b"ftyp" in response.content
    assert client.get(detail["thumbnail_url"]).content.startswith(b"\xff\xd8")
    files = {a["kind"]: client.get(a["url"]) for a in detail["artifacts"]}
    assert "1,male,4,80" in files["tracks"].text
    assert files["monitoring"].json() == detail["metadata"]
    assert "clear" in files["water"].text
    overview = client.get("/api/overview?pond=A").json()
    assert overview["summary"]["avg_length_mm"] == 80
    assert sum(row["count"] for row in overview["distributions"]["length"]) == 1
    with worker.sessions() as db:
        board = build_board(db, dict(title="length", ponds=["A"],
                            periods=[dict(id="p", label="test", start_date="2026-09-20", end_date="2026-09-20")],
                            charts=[dict(type="bar", title="length", metric="length_mm",
                                         secondary_metric=None, group_by="pond")]))
    assert board["descriptive_summary"][0]["metrics"]["length_mm"]["mean"] == 80
    assert board["period_summaries"][0]["valid_length"] == 1


def test_corrupt_summary_fails_atomically_then_retry_succeeds(client, settings, worker):
    job_id = submit(client, settings)
    marker = settings.analyzer_root / "malformed"
    marker.touch()
    failed = run(client, worker, job_id)
    assert failed["status"] == "failed" and "格式" in failed["error"]
    assert not failed["tracks"] and not failed["artifacts"] and failed["result_video_url"] is None
    assert failed["source_video_url"]
    marker.unlink()
    assert client.post(f"/api/jobs/{job_id}/retry").status_code == 202
    completed = run(client, worker, job_id)
    assert completed["status"] == "completed" and len(completed["tracks"]) == 2
    attempts = settings.storage_root / "jobs" / job_id
    assert len(list(attempts.glob("attempt-*"))) == 2
    assert len(list(attempts.glob("*/source.mp4"))) == 1


def test_turbid_stop_has_no_result_video(client, settings, worker):
    detail = run(client, worker, submit(client, settings, "stop"))
    assert detail["status"] == "stopped" and detail["water_label"] == "turbid"
    assert not detail["tracks"] and detail["result_video_url"] is None
