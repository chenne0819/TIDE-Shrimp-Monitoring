"""Measurement rules shared by the importer, API and assistant. Keep dependency-free."""
import math
from statistics import mean

DIMENSIONS = ("length_mm", "width_mm", "weight_g")


def measurement(value) -> float | None:
    """Counts and confidence scores have different rules and may legitimately be zero."""
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def averages(tracks):
    result = {}
    for field in DIMENSIONS:
        values = [track[field] for track in tracks if track[field] is not None]
        result[f"avg_{field}"] = round(mean(values), 3) if values else None
    return result
