from datetime import timedelta
import json
from pathlib import Path
import tomllib
from uuid import uuid4

import pytest

from app.database import Job, utcnow
from app.results import read_results
from app.worker import LostLease, QueueWorker, ingest_inbox


def queued(worker, settings):
    job_id = str(uuid4())
    directory = settings.storage_root / "jobs" / job_id
    directory.mkdir(parents=True)
    source = directory / "original.mp4"
    source.write_bytes(b"source")
    with worker.sessions() as db:
        db.add(Job(id=job_id, filename="source.mp4", pond="A-01", recorded_at=utcnow(), source_path=source.relative_to(settings.storage_root).as_posix()))
        db.commit()
    return job_id


def test_claim_commits_and_recovery_is_conservative(settings):
    one, two = QueueWorker(settings), QueueWorker(settings)
    try:
        first, second = queued(one, settings), queued(one, settings)
        assert one.claim() == first
        assert two.claim() == second
        assert one.claim() is None
        with one.sessions() as db:
            job = db.get(Job, first)
            assert job.status == "processing" and job.attempts == 1
            job.lease_until = utcnow() - timedelta(seconds=1)
            db.commit()
        assert two.claim() is None
        with one.sessions() as db:
            assert db.get(Job, first).status == "failed"
            assert db.get(Job, second).status == "processing"
        with pytest.raises(LostLease):
            one.heartbeat(first, force=True)
    finally:
        one.close()
        two.close()


def test_worker_failure_is_persisted(settings, monkeypatch):
    worker = QueueWorker(settings)
    job_id = queued(worker, settings)
    assert worker.claim() == job_id
    monkeypatch.setattr(worker, "transcode", lambda *args: (_ for _ in ()).throw(RuntimeError("bad video")))
    worker.process(job_id)
    with worker.sessions() as db:
        job = db.get(Job, job_id)
        assert job.status == "failed" and job.error
        assert job.worker_id is None and job.lease_until is None
    worker.close()


def test_worker_fails_retired_mode_before_processing_video(settings, monkeypatch):
    worker = QueueWorker(settings)
    try:
        job_id = queued(worker, settings)
        with worker.sessions() as db:
            db.get(Job, job_id).mode = "predict"
            db.commit()
        assert worker.claim() == job_id
        monkeypatch.setattr(worker, "command", lambda *args, **kwargs: pytest.fail("Unexpected subprocess"))
        worker.process(job_id)
        with worker.sessions() as db:
            job = db.get(Job, job_id)
            assert job.status == "failed" and job.error == "此分析模式已停用，請重新上傳影片。"
            assert job.worker_id is None and job.lease_until is None
    finally:
        worker.close()


@pytest.mark.parametrize("legacy_summary", [False, True])
def test_import_current_and_historical_export_schemas_and_nulls(tmp_path, legacy_summary):
    (tmp_path / "monitoring.json").write_text(json.dumps({"status": "completed", "water_model": "C:/private/model.pth"}))
    (tmp_path / "water_quality.csv").write_text("water_label,water_confidence\nturbid,0.95\n")
    if legacy_summary:
        name = "per_shrimp_summary.csv"
        header = "Shrimp_ID,Final_Label,Total_Seen,mean_length_mm,mean_width_mm,mean_weight_g\n"
    else:
        name = "per_shrimp.csv"
        header = "track_id,final_label,observations,mean_length_mm,mean_width_mm,mean_weight_g\n"
    (tmp_path / name).write_text(header + "1,male,100,70,12,3\n2,Female,1,90,nan,5\n3,Unknown,0,0,0,0\n")
    result = read_results(tmp_path)
    assert len(result["tracks"]) == 2
    assert result["avg_length_mm"] == 80 and result["avg_weight_g"] == 4
    assert result["avg_width_mm"] == 12
    assert result["tracks"][0]["label"] == "Male"
    assert "water_model" not in result["metadata"]
    assert result["water_label"] == "turbid"


def test_stopped_water_does_not_require_track_csv(tmp_path):
    (tmp_path / "monitoring.json").write_text('{"status":"skipped_turbid"}')
    result = read_results(tmp_path)
    assert result["status"] == "stopped" and result["tracks"] == []


def test_general_mode_short_sex_labels(tmp_path):
    (tmp_path / "monitoring.json").write_text('{"status":"completed"}')
    (tmp_path / "per_shrimp.csv").write_text("track_id,final_label,observations\n1,M,40\n2,F,40\n3,obs,8\n")
    assert [track["label"] for track in read_results(tmp_path)["tracks"]] == ["Male", "Female", "Unknown"]


def test_inbox_ready_and_duplicate_after_restart(settings, tmp_path):
    worker = QueueWorker(settings)
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "test.mp4").write_bytes(b"video")
    assert ingest_inbox(settings, worker.sessions, inbox) == 0
    (inbox / "test.json").write_text('{"pond":"B-02","recorded_at":"2026-09-20","max_frames":8}')
    (inbox / "test.mp4.ready").touch()
    assert ingest_inbox(settings, worker.sessions, inbox) == 1
    assert (inbox / "test.mp4.ingested").exists() and (inbox / "test.mp4").exists()
    (inbox / "test.mp4.ready").touch()
    assert ingest_inbox(settings, worker.sessions, inbox) == 0
    with worker.sessions() as db:
        jobs = db.query(Job).all()
        assert len(jobs) == 1 and jobs[0].pond == "B-02" and jobs[0].max_frames == 8
    worker.close()


def test_inbox_bad_metadata_does_not_queue(settings, tmp_path):
    worker = QueueWorker(settings)
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "bad.mp4").write_bytes(b"video")
    (inbox / "bad.mp4.ready").touch()
    (inbox / "bad.json").write_text('{"max_frames":-1}')
    assert ingest_inbox(settings, worker.sessions, inbox) == 0
    assert (inbox / "bad.mp4.error.txt").exists()
    with worker.sessions() as db:
        assert db.query(Job).count() == 0
    worker.close()


@pytest.mark.parametrize("mode", ["general", "head_tail"])
@pytest.mark.parametrize("limit,policy,tracker,threshold", [
    (None, "report", "bytetrack.yaml", None), (4, "stop", "../private/custom.yaml", 0.17),
])
def test_worker_passes_job_toml_and_imports_measurements(settings, monkeypatch, mode, limit, policy, tracker, threshold):
    template = settings.analyzer_root / "general_track/config.toml"
    template.parent.mkdir()
    template.write_text(f'''obb_model = "../model/obb.pt"
classifier_model = "../model/cnn.pt"
water_model = "../model/water.pth"
biometrics_model_dir = "../model/biometrics"
tracker = "{tracker}"
conf = 0.42
iou = 0.25
imgsz = 768
max_frames = 1
preview_only = true
smooth_video = false
water_quality = false
biometrics = false
weight_mode = "length-width"
pixels_per_mm = 3.2
measurement_reference_size = [960, 540]
''', encoding="utf-8")
    if threshold is not None:
        with template.open("a", encoding="utf-8") as file:
            file.write(f"cnn_threshold = {threshold}\n")
    original = template.read_bytes()
    worker = QueueWorker(settings)
    try:
        job_id = queued(worker, settings)
        with worker.sessions() as db:
            job = db.get(Job, job_id)
            job.mode, job.max_frames, job.water_policy = mode, limit, policy
            job.source_browser_path = job.source_path
            db.commit()
        assert worker.claim() == job_id
        calls = []

        def command(command, current_id, log_path, cwd=None):
            calls.append(command)
            assert current_id == job_id and cwd == settings.analyzer_root
            assert command[1:4] == ["-m", "general_track.run_track", "--config"]
            assert len(command) == 5
            with Path(command[4]).open("rb") as file:
                config = tomllib.load(file)
            assert config["water_quality"] and config["biometrics"]
            assert config["smooth_video"] is True
            assert not any(config[name] for name in ("preview", "preview_only", "debug", "save_crops"))
            assert config["water_policy"] == policy and config.get("max_frames") == limit
            assert Path(config["obb_model"]) == settings.analyzer_root / "model/obb.pt"
            assert config["tracker"] == (tracker if tracker == "bytetrack.yaml" else str((template.parent / tracker).resolve()))
            assert config["measurement_reference_size"] == [960, 540]
            assert Path(config["video"]).is_file()
            output = Path(config["output_root"])
            assert output.is_relative_to(settings.storage_root / "jobs" / job_id)
            output.mkdir()
            (output / "monitoring.json").write_text('{"status":"completed","biometrics_enabled":true}')
            (output / "per_shrimp.csv").write_text(
                "track_id,final_label,observations,mean_length_mm,mean_width_mm,mean_weight_g\n1,male,4,120,18,12\n")
            (output / "water_quality.csv").write_text("water_label,water_confidence\nclear,0.96\n")
            (output / "result.mp4").write_bytes(b"result")

        def transcode(source, destination, *args):
            destination.write_bytes(source.read_bytes())
            return 4

        monkeypatch.setattr(worker, "command", command)
        monkeypatch.setattr(worker, "transcode", transcode)
        worker.process(job_id)
        with worker.sessions() as db:
            job = db.get(Job, job_id)
            assert job.status == "completed" and job.processed_frames == 4
            assert job.water_label == "clear" and job.shrimp_count == 1
            assert (job.avg_length_mm, job.avg_width_mm, job.avg_weight_g) == (120, 18, 12)
            assert job.tracks[0].label == "Male"
            assert job.details["analysis_settings"] == {
                "cnn_threshold": threshold, "conf": 0.42, "iou": 0.25, "imgsz": 768,
                "tracker": Path(tracker).name, "smooth_video": True, "weight_mode": "length-width",
                "pixels_per_mm": 3.2, "measurement_reference_size": [960, 540],
                "obb_model": "obb.pt", "classifier_model": "cnn.pt",
            }
            public_metadata = settings.storage_root / job.artifacts["monitoring"]
            assert json.loads(public_metadata.read_text(encoding="utf-8")) == job.details
        assert len(calls) == 1 and template.read_bytes() == original
    finally:
        worker.close()


def test_default_analyzer_python_prefers_repository_root_env(tmp_path, monkeypatch):
    from app.config import Settings
    analyzer = tmp_path / "tracking"
    root_python = tmp_path / ".venv/Scripts/python.exe"
    legacy_python = analyzer / ".venv/Scripts/python.exe"
    for path in (root_python, legacy_python):
        path.parent.mkdir(parents=True)
        path.touch()
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.setenv("ANALYZER_ROOT", str(analyzer))
    monkeypatch.delenv("ANALYZER_PYTHON", raising=False)
    assert Settings.from_env().analyzer_python == root_python
    monkeypatch.setenv("ANALYZER_PYTHON", str(legacy_python))
    assert Settings.from_env().analyzer_python == legacy_python
