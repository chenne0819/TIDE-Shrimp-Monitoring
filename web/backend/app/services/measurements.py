"""SQL counterpart of measurement(), also used for read-only legacy cache correction."""
import sys

from sqlalchemy import case, func, or_, select

from ..database import Track
from ..measurements import DIMENSIONS


def valid_column(field):
    # The upper bound also excludes PostgreSQL NaN and positive infinity.
    return case(((field > 0) & (field <= sys.float_info.max), field))


def legacy_averages(db, jobs):
    """Only examine the displayed legacy page. Do not fetch individual track objects."""
    ids = [job.id for job in jobs if job.status == "completed" and job.shrimp_count
           and "schema_version" not in job.details]
    if not ids:
        return {}
    averages = []
    invalid = []
    for name in DIMENSIONS:
        field = getattr(Track, name)
        value = valid_column(field)
        averages.append(func.avg(value).label(f"avg_{name}"))
        invalid.append(func.count(field) > func.count(value))
    query = (select(Track.job_id, *averages).where(Track.job_id.in_(ids))
             .group_by(Track.job_id).having(or_(*invalid)))
    return {row.job_id: {col.name: round(row[col.name], 3) if row[col.name] is not None else None
                         for col in averages} for row in db.execute(query).mappings()}
