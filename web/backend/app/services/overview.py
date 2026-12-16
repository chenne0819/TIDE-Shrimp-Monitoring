from collections import Counter, defaultdict

from sqlalchemy import and_, case, func, select

from ..database import Job, Track
from ..dates import TAIPEI, aware
from .jobs import filters, serialize_jobs
from .measurements import valid_column


# Histogram edges are inclusive on the left, exclusive on the right.
MEASURES = {
    "length": ("length_mm", (60, 80, 100, 120)),
    "width": ("width_mm", (10, 15, 20, 25)),
    "weight": ("weight_g", (2, 4, 6, 8)),
}
SEX_LABELS = ("Male", "Female", "Unknown")


def track_aggregates():
    columns = [func.count(Track.id).label("shrimp_count")]
    for name, edges in MEASURES.values():
        field = valid_column(getattr(Track, name))
        columns.extend((func.sum(field).label(name + "_sum"),
                        func.count(field).label(name + "_count")))
        ranges = [field < edges[0], *(and_(field >= lo, field < hi) for lo, hi in zip(edges, edges[1:])),
                  field >= edges[-1]]
        for i, in_bucket in enumerate(ranges):
            columns.append(func.count(case((in_bucket, 1))).label(f"{name}_{i}"))
    for label in SEX_LABELS:
        columns.append(func.count(case((Track.label == label, 1))).label(label.lower()))
    return columns


def measurements(counts):
    result = {
        "shrimp_count": counts["shrimp_count"],
        "clear_count": counts["clear_count"],
        "turbid_count": counts["turbid_count"],
    }
    for name, _ in MEASURES.values():
        count = counts[name + "_count"]
        result[f"avg_{name}"] = round(counts[name + "_sum"] / count, 3) if count else None
    return result


def histogram(name, edges, counts):
    labels = [f"<{edges[0]}", *(f"{low}–{high}" for low, high in zip(edges, edges[1:])), f"≥{edges[-1]}"]
    return [{"label": label, "count": counts[f"{name}_{i}"]} for i, label in enumerate(labels)]


def get_overview(db, start_date, end_date, pond):
    where = filters(start_date, end_date, pond)
    columns = track_aggregates()
    statement = (select(Job.recorded_at, Job.status, Job.water_label, *columns)
                 .outerjoin(Track, and_(Track.job_id == Job.id, Job.status == "completed"))
                 .where(*where).group_by(Job.id, Job.recorded_at, Job.status, Job.water_label))
    total = Counter()
    days = defaultdict(Counter)
    for row in db.execute(statement).mappings():
        day = aware(row["recorded_at"]).astimezone(TAIPEI).date().isoformat()
        counts = {col.name: row[col.name] or 0 for col in columns}
        counts.update(videos=1, completed=int(row["status"] == "completed"),
                      processing=int(row["status"] in {"queued", "processing"}),
                      clear_count=int(row["water_label"] == "clear"), turbid_count=int(row["water_label"] == "turbid"))
        total.update(counts)
        days[day].update(counts)

    recent = (select(Job).where(*where)
              .order_by(Job.created_at.desc(), Job.recorded_at.desc()).limit(6))
    return {
        "summary": {"jobs_total": total["videos"], "completed": total["completed"],
                    "processing": total["processing"], **measurements(total)},
        "daily": [{"date": day, "videos": counts["videos"], **measurements(counts)}
                  for day, counts in sorted(days.items())],
        "distributions": {kind: histogram(name, edges, total) for kind, (name, edges) in MEASURES.items()},
        "sex": {label.lower(): total[label.lower()] for label in SEX_LABELS},
        "recent_jobs": serialize_jobs(db, db.scalars(recent).all()),
        "available_ponds": list(db.scalars(select(Job.pond).distinct().order_by(Job.pond))),
    }
