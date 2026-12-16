"""Computed evidence and history projections shared by new and saved runs."""
import json

from ..measurements import DIMENSIONS
from .prompts import encode


def selected_dimensions(plan):
    requests = [*(plan or {}).get("charts", []), *(plan or {}).get("statistics", [])]
    return list(dict.fromkeys(metric for request in requests
                             for metric in (request.get("metric"), request.get("secondary_metric"))
                             if metric in DIMENSIONS))


def computed_facts(board):
    """Persist summaries and bounded aggregate rows, never paths or raw scatter tracks."""
    keys = ("id", "title", "generated_at", "demo", "timezone", "query", "kpis", "statistics",
            "descriptive_summary", "warnings", "total_jobs", "total_tracks", "period_summaries", "observed_ponds", "metadata")
    facts = {key: board[key] for key in keys if key in board}
    facts["charts"] = []
    for chart in board.get("charts", [])[:8]:
        summary = {key: chart[key] for key in ("id", "type", "title", "description", "series", "note", "sample_count") if key in chart}
        # Non-scatter templates contain aggregated categories/days/bins, needed
        # for grounded water/sex proportions and trends. Point samples do not.
        rows = chart.get("data", [])
        if chart.get("type") in {"line", "area", "bar", "stacked_bar", "histogram", "boxplot", "heatmap", "donut", "table"}:
            summary.update(data=rows[:80], total_chart_rows=len(rows), rows_truncated=len(rows) > 80)
        facts["charts"].append(summary)
    # JSON conversion detaches mutable provider/test objects and rejects NaN/Infinity.
    return json.loads(encode(facts))


def context_facts(facts):
    """Bound the planner context while retaining the full per-period descriptive values."""
    result = {key: facts[key] for key in ("title", "generated_at", "demo", "timezone", "query", "total_jobs", "total_tracks", "observed_ponds") if key in facts}
    for key, limit in (("descriptive_summary", 2), ("statistics", 12), ("kpis", 8), ("period_summaries", 2), ("warnings", 12), ("charts", 8)):
        values = facts.get(key, [])
        result[key] = values[:limit] if isinstance(values, list) else []
        if key == "statistics":
            result["statistics_total"] = len(values) if isinstance(values, list) else 0
            result["statistics_truncated"] = isinstance(values, list) and len(values) > limit
    return result


def legacy_plan(board):
    """Older boards have scope but no saved plan; infer dimensions from computed series labels."""
    query = board.get("query") or {}
    if not query.get("periods"):
        return None
    dimensions = []
    for chart in board.get("charts", []):
        labels = str(chart.get("description", "")) + " ".join(str(item.get("label", "")) for item in chart.get("series", []))
        for text, metric in (("長度", "length_mm"), ("寬度", "width_mm"), ("重量", "weight_g")):
            if text in labels and metric not in dimensions:
                dimensions.append(metric)
    return {"title": str(board.get("title") or "前次量測")[:100], "periods": query["periods"], "ponds": query.get("ponds", []),
            "charts": [], "statistics": [{"method": "descriptive", "metric": metric, "secondary_metric": None,
                                           "group_by": "period", "unit": "track"} for metric in dimensions or DIMENSIONS], "presentation": "answer"}
