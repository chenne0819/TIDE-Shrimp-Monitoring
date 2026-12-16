"""Orchestrate analysis tasks, retaining capacity until cancellation has drained."""
import asyncio
import logging
import os

from . import providers
from .facts import computed_facts, context_facts
from .planning import choose_plan, maximum_followup
from .prompts import answer_prompt, skill_instructions
from .runs import ACTIVE, RunStore, activity_step
from .schemas import AgentAnswer

__all__ = ["ACTIVE", "AssistantService", "computed_facts", "context_facts", "maximum_followup"]
logger = logging.getLogger(__name__)


class AssistantService:
    def __init__(self, sessions):
        self.sessions = sessions
        self.runs = RunStore(sessions)
        self.tasks: dict[str, asyncio.Task] = {}
        self.max_concurrent = max(1, min(4, int(os.getenv("TIDE_AI_MAX_CONCURRENT", "2"))))
        self.timeout = max(30, min(600, int(os.getenv("TIDE_AI_RUN_TIMEOUT_SECONDS", "240"))))

    def recover_interrupted(self):
        self.runs.recover_interrupted()

    def _state(self, message_id, status, **updates):
        self.runs.transition(message_id, status, **updates)

    def _context(self, message_id):
        return self.runs.context(message_id)

    def has_capacity(self):
        return sum(not task.done() for task in self.tasks.values()) < self.max_concurrent

    def start(self, message_id, question):
        task = asyncio.create_task(self._run(message_id, question), name=f"tide-analysis-{message_id}")
        self.tasks[message_id] = task
        task.add_done_callback(lambda done: self.tasks.pop(message_id, None))

    async def _owned_thread(self, function, *args):
        """Keep this run's capacity until its read-only thread actually finishes.

        Cancelling asyncio.to_thread only cancels the waiter, not the SQL/Python
        operation. Wait and drain it even if another HTTP cancel or shutdown
        cancellation arrives, so a client cannot accumulate uncounted workers.
        """
        worker = asyncio.create_task(asyncio.to_thread(function, *args))
        try:
            await asyncio.wait({worker})
            return worker.result()
        except asyncio.CancelledError:
            while not worker.done():
                try:
                    await asyncio.wait({worker})
                except asyncio.CancelledError:
                    continue
                except Exception:
                    break
            # Retrieve an exception raised after cancellation; cancellation still
            # wins and no late result is published or left as an unhandled task.
            if worker.done() and not worker.cancelled():
                worker.exception()
            raise

    def _analyze(self, plan, demo):
        from .analytics import build_board
        with self.sessions() as db:
            return build_board(db, plan, demo=demo)

    async def _generate(self, message_id, question):
        self._state(message_id, "planning", activities=[activity_step(
            "context", "running", "讀取可用日期、池別與先前已計算的結果。")])
        instructions = skill_instructions()
        context = await self._owned_thread(self._context, message_id)
        catalog = context["catalog"]
        self._state(message_id, "planning", activities=[
            activity_step("context", "completed", "已讀取資料目錄與先前結果；尚未執行新的量測查詢。", {
                "demo": context["demo"], "today": catalog.get("today"), "timezone": catalog.get("timezone"),
                "earliest_date": catalog.get("earliest_date"), "latest_date": catalog.get("latest_date"),
                "pond_count": len(catalog.get("available_ponds", [])),
            }),
            activity_step("plan", "running", "判斷可直接回答，或需要新的查詢與圖表。"),
        ])
        decision, provider, focus = await choose_plan(instructions, context, question)
        if decision.action in {"answer", "clarify"}:
            self._direct_reply(message_id, decision, focus, context["demo"])
            return
        plan = decision.plan
        board, facts = await self._query(message_id, plan, context["demo"])
        prompt = answer_prompt(instructions, question, plan.presentation, facts)
        await self._narrate(message_id, provider, prompt, plan, board, context["demo"])

    def _direct_reply(self, message_id, decision, focus_plan, demo):
        clarification = decision.action == "clarify"
        detail = ("已整理需要釐清的問題；尚未查詢影片或建立圖表。" if clarification else
                  "已依先前計算結果或指標定義回答；沒有執行新的量測查詢或更新圖表。")
        self._state(message_id, "completed", content=decision.clarification, followups=[],
                    result={"presentation": "answer", "plan": focus_plan, "facts": {}}, activities=[
            activity_step("plan", "completed", "需要先釐清問題。" if clarification else "這次可直接回答，無需新的查詢或圖表。",
                          {"presentation": "answer"}),
            activity_step("complete", "completed", detail, {
                "outcome": "clarification" if clarification else "cached_answer", "demo": demo,
                "presentation": "answer", "total_jobs": 0, "total_tracks": 0,
                "chart_count": 0, "statistics_count": 0, "periods": [],
            }),
        ])

    async def _query(self, message_id, plan, demo):
        saved_plan = plan.model_dump(mode="json")
        periods = saved_plan["periods"]
        show_board = plan.presentation == "board"
        result = {"plan": saved_plan, "presentation": plan.presentation, "facts": {}}
        metrics = list(dict.fromkeys(metric for request in [*plan.charts, *plan.statistics]
                                    for metric in (request.metric, request.secondary_metric) if metric))
        # Commit the confirmed presentation before entering the read-only query.
        # Clients can keep the existing board during a numeric follow-up.
        self._state(message_id, "querying", result=result, activities=[
            activity_step("plan", "completed", "查詢計畫已通過格式、日期與分析方法白名單驗證。", {
                "periods": periods, "ponds": plan.ponds, "metrics": metrics,
                "chart_types": list(dict.fromkeys(chart.type for chart in plan.charts)),
                "statistics_methods": list(dict.fromkeys(item.method for item in plan.statistics)),
                "presentation": plan.presentation,
            }),
            activity_step("query", "running", "正在查詢已完成的影片，並依有效量測計算統計。", {"periods": periods}),
        ])
        board = await self._owned_thread(self._analyze, plan, demo)
        total_jobs, total_tracks = board["total_jobs"], board["total_tracks"]
        chart_count, statistics_count = len(board.get("charts", [])), len(board.get("statistics", []))
        facts = computed_facts(board)
        result["facts"] = facts
        count_detail = f"已查詢 {total_jobs} 段影片、{total_tracks} 個追蹤 ID（不同影片分開計數）。"
        activities = [activity_step("query", "completed", count_detail, {
            "total_jobs": total_jobs, "total_tracks": total_tracks, "periods": periods,
            "statistics_count": statistics_count, "presentation": plan.presentation,
        })]
        if show_board:
            activities.append(activity_step("charts", "completed", f"已建立 {chart_count} 張圖表與 {statistics_count} 項統計結果；各項有效樣本數分別計算。", {
                "chart_count": chart_count, "statistics_count": statistics_count, "total_tracks": total_tracks, "periods": periods,
                "presentation": "board",
                "chart_samples": [{"type": chart["type"], "title": chart["title"], "sample_count": chart["sample_count"]}
                                  for chart in board.get("charts", [])],
            }))
        activities.append(activity_step("answer", "running", "根據程式計算的結果產生文字回覆。"))
        # Persist trusted facts atomically before narration. A model failure or
        # cancellation cannot lose a completed computation or replace an old board.
        self._state(message_id, "answering", board=board if show_board else None, result=result, activities=activities)
        return board, facts

    async def _narrate(self, message_id, provider, prompt, plan, board, demo):
        show_board = plan.presentation == "board"
        total_jobs, total_tracks = board["total_jobs"], board["total_tracks"]
        chart_count, statistics_count = len(board.get("charts", [])), len(board.get("statistics", []))
        periods = [period.model_dump(mode="json") for period in plan.periods]
        try:
            provider = provider or providers.make_provider()
            answer = AgentAnswer.model_validate(await provider.generate(prompt, AgentAnswer.model_json_schema()))
        except (providers.ProviderError, ValueError):
            error = (("圖表已完成" if chart_count else "統計已完成") + "，但 AI 文字回覆未完成。可先查看結果，或重新提問。" if show_board else
                     "統計已計算並保存，但 AI 文字回覆未完成。這次未更新圖表，可重新提問。")
            self._state(message_id, "failed", error=error)
            return
        summary = f"已查詢 {total_jobs} 段影片、{total_tracks} 個追蹤 ID，"
        summary += (f"建立 {chart_count} 張圖表與 {statistics_count} 項統計結果並完成文字說明。" if show_board else
                    f"完成 {statistics_count} 項統計；這次僅在對話中回答，未更新圖表。")
        if demo:
            summary = "示範分析：" + summary
        self._state(message_id, "completed", content=answer.answer, followups=answer.followups, activities=[
            activity_step("answer", "completed", "已儲存文字回覆與後續問題。"),
            activity_step("complete", "completed", summary, {
                "outcome": "analysis" if show_board else "statistics_answer", "demo": demo,
                "presentation": plan.presentation, "total_jobs": total_jobs, "total_tracks": total_tracks,
                "chart_count": chart_count if show_board else 0, "statistics_count": statistics_count, "periods": periods,
            }),
        ])

    async def _run(self, message_id, question):
        try:
            async with asyncio.timeout(self.timeout):
                await self._generate(message_id, question)
        except asyncio.CancelledError:
            self._state(message_id, "cancelled", error=None)
            raise
        except TimeoutError:
            self._state(message_id, "failed", error="分析超過時間限制，已停止這次請求。請縮小範圍後再試。")
        except providers.ProviderError as exc:
            self._state(message_id, "failed", error=str(exc)[:400])
        except ValueError:
            self._state(message_id, "failed", error="查詢範圍或模型回傳格式無效。請縮小日期範圍，或換個問法。")
        except Exception:
            logger.exception("AI analysis failed for message %s", message_id)
            self._state(message_id, "failed", error="這次分析未完成，請稍後再試。")

    async def cancel(self, message_id):
        task = self.tasks.get(message_id)
        if task and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._state(message_id, "cancelled")

    async def close(self):
        tasks = list(self.tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
