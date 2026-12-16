"""Current, versioned and historical tracking exports consumed by the worker."""
import json
from uuid import uuid4

import pytest

from app.assistant.analytics import build_board
from app.database import Job, Track
from app.results import InvalidExport, read_results
from app.storage import parse_recorded_at


def export(root, contents, **metadata):
    (root / "monitoring.json").write_text(json.dumps({"status": "completed", **metadata}), encoding="utf-8")
    (root / "per_shrimp.csv").write_text(contents, encoding="utf-8-sig")


@pytest.mark.parametrize("contents", [
    "entity_id,observations\n1,2\n",
    "track_id,frames\n1,2\n",
    "track_id,observations,track_id\n1,2,3\n",
    "track_id,observations\n1,2\n1,3\n",
    "track_id,observations\n1,1.5\n",
    "track_id,observations\n,3\n",
    "track_id,observations\n1\n",
    "track_id,observations\n1,2,3\n",
    "track_id,observations\n1,nan\n",
])
def test_unreadable_summary_cannot_become_an_empty_success(tmp_path, contents):
    export(tmp_path, contents)
    with pytest.raises(InvalidExport):
        read_results(tmp_path)


@pytest.mark.parametrize("metadata", [
    {"schema_version": 2, "summary_rows": 1},
    {"schema_version": True, "summary_rows": 1},
    {"schema_version": 1},
    {"schema_version": 1, "summary_rows": 2},
    {"schema_version": 1, "summary_rows": True},
    {"status": "no_frames"},
    {"status": "unexpected"},
])
def test_unsupported_metadata_is_not_publishable(tmp_path, metadata):
    export(tmp_path, "track_id,observations,final_label\n1,2,male\n", **metadata)
    with pytest.raises(InvalidExport):
        read_results(tmp_path)


def test_zero_tracks_vs_incomplete_versioned_export(tmp_path):
    export(tmp_path, "")
    assert read_results(tmp_path)["tracks"] == []
    export(tmp_path, "", schema_version=1, summary_rows=0)
    with pytest.raises(InvalidExport):
        read_results(tmp_path)
    export(tmp_path, "track_id,observations,final_label\n", schema_version=1, summary_rows=0)
    assert read_results(tmp_path)["tracks"] == []


@pytest.mark.parametrize("missing", ["final_label", "mean_length_mm", "mean_width_mm", "mean_weight_g"])
def test_versioned_biometric_header_is_checked_even_without_rows(tmp_path, missing):
    fields = ["track_id", "final_label", "observations", "mean_length_mm", "mean_width_mm", "mean_weight_g"]
    fields.remove(missing)
    export(tmp_path, ",".join(fields) + "\n", schema_version=1, summary_rows=0, biometrics_enabled=True)
    with pytest.raises(InvalidExport, match=missing):
        read_results(tmp_path)


def test_measurements_are_independently_cleaned_without_dropping_ids(tmp_path):
    export(tmp_path, "track_id,observations,mean_length_mm,mean_width_mm,mean_weight_g\n"
                     "1,50,80,0,-3\n2,1,0,12,inf\n3,0,500,10,4\n")
    (tmp_path / "water_quality.csv").write_text("water_label,water_confidence\nclear,0\n")
    result = read_results(tmp_path)
    assert len(result["tracks"]) == 2
    assert result["tracks"][1]["length_mm"] is None
    assert result["avg_length_mm"] == 80 and result["avg_width_mm"] == 12
    assert result["avg_weight_g"] is None
    assert result["water_confidence"] == 0


def test_historical_measurements_agree_across_all_views(client):
    job_id = str(uuid4())
    day = "2026-09-20"
    with client.app.state.sessions.begin() as db:
        job = Job(id=job_id, filename="old.mp4", source_path="old.mp4", recorded_at=parse_recorded_at(day),
                  status="completed", pond="A", shrimp_count=2, avg_length_mm=40, avg_width_mm=5)
        job.tracks = [Track(track_id="1", length_mm=80, width_mm=-2, weight_g=float("inf")),
                      Track(track_id="2", length_mm=0, width_mm=12, weight_g=None)]
        db.add(job)
    overview = client.get("/api/overview").json()
    detail = client.get(f"/api/jobs/{job_id}").json()
    for item in [overview["summary"], overview["daily"][0], overview["recent_jobs"][0],
                 client.get("/api/jobs").json()["items"][0], detail]:
        assert item["shrimp_count"] == 2
        assert item["avg_length_mm"] == 80 and item["avg_width_mm"] == 12
        assert item["avg_weight_g"] is None
    assert sum(row["count"] for row in overview["distributions"]["length"]) == 1
    assert sum(row["count"] for row in overview["distributions"]["weight"]) == 0
    assert {t["track_id"]: t["length_mm"] for t in detail["tracks"]} == {"1": 80, "2": None}
    with client.app.state.sessions() as db:
        assert db.get(Job, job_id).avg_length_mm == 40  # Reading never rewrites historical storage.
        board = build_board(db, dict(title="old", ponds=["A"],
                            periods=[dict(id="p", label="day", start_date=day, end_date=day)],
                            charts=[dict(type="bar", title="test", metric="length_mm",
                                         secondary_metric=None, group_by="pond")]))
    length = board["descriptive_summary"][0]["metrics"]["length_mm"]
    assert (length["count"], length["mean"]) == (1, 80)
