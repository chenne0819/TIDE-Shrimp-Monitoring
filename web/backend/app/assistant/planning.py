"""Resolve exact cached follow-ups before consulting the planner."""
from copy import deepcopy
import math
import re

from ..measurements import DIMENSIONS
from . import providers
from .presentation import overview_presentation, wants_overview
from .prompts import planning_prompt
from .schemas import AgentDecision, AnalysisPlan

DIMENSION_LABELS = {"length_mm": ("估計長度", "mm"), "width_mm": ("估計寬度", "mm"), "weight_g": ("估計重量", "g")}


def maximum_followup(question, context):
    """Resolve only small, scope-preserving maximum follow-ups; all other intent goes to the planner."""
    text = re.sub(r"[\s，。？！,.?!]", "", question)
    if "最大" not in text or len(text) > 48:
        return None
    # An explicit date, pond, grouping, test or visualization request cannot hit this cache.
    remainder = re.sub(r"最大值|最大|估計長度|估計寬度|估計重量|長度|寬度|重量|是多少|有多大|多少|多大|請問|所以|剛剛|剛才|上面|蝦隻|蝦子|這個|那個|那|的|呢|是|它|他|值", "", text)
    if remainder:
        return None
    previous = context.get("previous_plan")
    if not previous or not previous.get("periods"):
        return None
    explicit = [metric for word, metric in (("長度", "length_mm"), ("寬度", "width_mm"), ("重量", "weight_g")) if word in text]
    dimensions = explicit or context.get("previous_dimensions") or list(DIMENSIONS)
    previous_requests = [*previous.get("charts", []), *previous.get("statistics", [])]
    group_by = "pond" if previous_requests and all(request.get("group_by") == "pond" for request in previous_requests) else "period"
    unit = "video_mean" if previous.get("statistics") and not previous.get("charts") and all(request.get("unit") == "video_mean" for request in previous["statistics"]) else "track"
    trusted = context.get("trusted_results") or []
    facts = trusted[0]["facts"] if trusted else {}
    summaries = facts.get("descriptive_summary", [])
    if group_by == "period" and unit == "track" and len(summaries) == len(previous["periods"]) and summaries:
        lines = []
        for summary in summaries:
            for metric in dimensions:
                values = summary.get("metrics", {}).get(metric, {})
                if "max" not in values or "count" not in values:
                    break
                label, suffix = DIMENSION_LABELS[metric]
                maximum, count = values["max"], values["count"]
                if maximum is None:
                    lines.append(f"{summary['label']}：{label}沒有有效量測。")
                elif isinstance(maximum, (int, float)) and math.isfinite(maximum):
                    lines.append(f"{summary['label']}：{label}最大為 {maximum:.12g} {suffix}（有效量測 {count} 筆）。")
                else:
                    break
            else:
                continue
            break
        else:
            scope = "；".join(f"{item['label']} {item['start_date']} 至 {item['end_date']}" for item in previous["periods"])
            ponds = "、".join(previous.get("ponds", [])) or "所有池別"
            reply = f"沿用前次範圍：{scope}；{ponds}。\n" + "\n".join(lines)
            reply += "\n這些是已計算的估計量測值；跨影片的追蹤 ID 分別計數。"
            if context.get("demo"):
                reply = "以下為合成示範量測。\n" + reply
            return AgentDecision(action="answer", clarification=reply)
    # No exact cached maximum (including pre-upgrade history): compute it, without replacing the board.
    plan = AnalysisPlan.model_validate({"title": "前次範圍的最大量測值", "periods": previous["periods"], "ponds": previous.get("ponds", []),
                                       "charts": [], "statistics": [{"method": "descriptive", "metric": metric, "secondary_metric": None,
                                                                      "group_by": group_by, "unit": unit} for metric in dimensions], "presentation": "answer"})
    return AgentDecision(action="analyze", plan=plan)


async def choose_plan(instructions, context, question):
    provider = None
    decision = maximum_followup(question, context)
    cached_maximum = decision is not None and decision.action == "answer"
    if decision is None:
        provider = providers.make_provider()
        prompt = planning_prompt(instructions, context, question)
        decision = AgentDecision.model_validate(await provider.generate(prompt, AgentDecision.model_json_schema()))
        if wants_overview(question) and decision.action == "answer":
            # One bounded correction: never reuse a prior query's dates to
            # manufacture a board when the planner omitted the new scope.
            correction = "\n\nAPPLICATION_VALIDATION: This question asks for an overview. Return analyze with a validated plan and suitable charts, or clarify if the requested data is unsupported. A text-only answer cannot fulfill this request."
            decision = AgentDecision.model_validate(await provider.generate(prompt + correction, AgentDecision.model_json_schema()))
            if decision.action == "answer":
                raise providers.ProviderError("AI 未提供這次總覽所需的查詢計畫，請重新送出問題。")
    decision = overview_presentation(decision, question)
    focus_plan = None
    if cached_maximum:
        focus_plan = deepcopy(context["previous_plan"])
        dimensions = [metric for text, metric in (("長度", "length_mm"), ("寬度", "width_mm"), ("重量", "weight_g")) if text in question]
        dimensions = dimensions or context.get("previous_dimensions") or list(DIMENSIONS)
        focus_plan.update(charts=[], statistics=[{"method": "descriptive", "metric": metric,
                          "secondary_metric": None, "group_by": "period", "unit": "track"} for metric in dimensions],
                          presentation="answer")
    return decision, provider, focus_plan
