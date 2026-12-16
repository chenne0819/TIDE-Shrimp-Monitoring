"""Compare the public response against a per-ID reference using positive measurements."""
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

from statistics import mean

import pytest

from sqlalchemy import select

from app.database import Job, Track
from app.storage import TAIPEI, aware
from app.services.jobs import filters, serialize_job


def average(values):
    present = [value for value in values if value is not None and value > 0]
    return round(mean(present), 3) if present else None


def reference_overview(db, start_date, end_date, pond):
    jobs = db.scalars(select(Job).where(*filters(start_date, end_date, pond)).order_by(Job.recorded_at.desc())).all()
    completed = [job for job in jobs if job.status == "completed"]
    tracks = [track for job in completed for track in job.tracks]
    grouped = {}
    for job in jobs:
        day = aware(job.recorded_at).astimezone(TAIPEI).date().isoformat()
        grouped.setdefault(day, []).append(job)
    daily = []
    for day, entries in sorted(grouped.items()):
        day_tracks = [track for job in entries if job.status == "completed" for track in job.tracks]
        daily.append({"date": day, "videos": len(entries), "shrimp_count": len(day_tracks),
                      "avg_length_mm": average(track.length_mm for track in day_tracks),
                      "avg_width_mm": average(track.width_mm for track in day_tracks),
                      "avg_weight_g": average(track.weight_g for track in day_tracks),
                      "clear_count": sum(job.water_label == "clear" for job in entries),
                      "turbid_count": sum(job.water_label == "turbid" for job in entries)})

    def histogram(field, boundaries, labels):
        result = [{"label": label, "count": 0} for label in labels]
        for track in tracks:
            value = getattr(track, field)
            if value is not None and value > 0:
                index = next((i for i, edge in enumerate(boundaries) if value < edge), len(boundaries))
                result[index]["count"] += 1
        return result

    return {
        "summary": {"jobs_total": len(jobs), "completed": len(completed),
                    "processing": sum(job.status in {"queued", "processing"} for job in jobs),
                    "shrimp_count": len(tracks), "avg_length_mm": average(track.length_mm for track in tracks),
                    "avg_width_mm": average(track.width_mm for track in tracks),
                    "avg_weight_g": average(track.weight_g for track in tracks),
                    "clear_count": sum(job.water_label == "clear" for job in jobs),
                    "turbid_count": sum(job.water_label == "turbid" for job in jobs)},
        "daily": daily,
        "distributions": {"length": histogram("length_mm", [60, 80, 100, 120], ["<60", "60–80", "80–100", "100–120", "≥120"]),
                          "width": histogram("width_mm", [10, 15, 20, 25], ["<10", "10–15", "15–20", "20–25", "≥25"]),
                          "weight": histogram("weight_g", [2, 4, 6, 8], ["<2", "2–4", "4–6", "6–8", "≥8"])},
        "sex": {label.lower(): sum(track.label == label for track in tracks) for label in ["Male", "Female", "Unknown"]},
        "recent_jobs": [serialize_job(job) for job in sorted(jobs, key=lambda job: job.created_at, reverse=True)[:6]],
        "available_ponds": list(db.scalars(select(Job.pond).distinct().order_by(Job.pond)).all()),
    }


@pytest.mark.parametrize("start,end,pond", [
    (None, None, None), (None, None, "A"), (None, None, "missing"),
    (date(2026, 9, 20), date(2026, 9, 20), None), (date(2026, 9, 21), None, "B"),
    (None, date(2026, 9, 19), None),
])
def test_sql_overview_matches_reference(client, start, end, pond):
    boundary = datetime(2026, 9, 19, 16, tzinfo=timezone.utc)
    statuses = ["completed", "completed", "queued", "processing", "failed", "stopped", "completed", "completed"]
    with client.app.state.sessions() as db:
        for i, status in enumerate(statuses):
            job = Job(id=str(uuid4()), filename=f"{i}.mp4", pond="A" if i % 2 == 0 else "B",
                      status=status, source_path="input", recorded_at=boundary + timedelta(hours=i * 5, seconds=-1),
                      created_at=boundary + timedelta(seconds=i // 2), water_label=(None, "clear", "turbid")[i % 3])
            if i != 6:
                lengths = [45.5, 50, 55, 59] if i == 0 else [None, 60, 80, 100, 120, 123.405]
                job.tracks = [Track(track_id=str(j), label=("Male", "Female", "Unknown")[j % 3],
                                    length_mm=length, width_mm=(None, 10, 15, 20, 25, 0)[j],
                                    weight_g=(None, 2, 4, 6, 8, 1)[j])
                              for j, length in enumerate(lengths)]
            db.add(job)
        db.commit()
    with client.app.state.sessions() as db:
        expected = reference_overview(db, start, end, pond)
    params = {"start_date": start, "end_date": end, "pond": pond}
    response = client.get("/api/overview", params={k: v for k, v in params.items() if v is not None})
    assert response.status_code == 200
    for row in [expected["summary"], *expected["daily"]]:
        for field in ("avg_length_mm", "avg_width_mm", "avg_weight_g"):
            if row[field] is not None:
                row[field] = pytest.approx(row[field], abs=0.001, rel=0)
    assert response.json() == expected
