"""Persist each message, its progress and its computed result in one transaction."""
from uuid import uuid4

from sqlalchemy import select

from ..database import utcnow
from .facts import computed_facts, context_facts, legacy_plan, selected_dimensions
from .models import Activity, AssistantResult, Conversation, Message

ACTIVE = frozenset({"planning", "querying", "answering"})
ACTIVITY_LABELS = {
    "context": "讀取資料範圍", "plan": "判斷問題與查詢範圍", "query": "查詢資料並計算統計",
    "charts": "建立圖表與統計結果", "answer": "撰寫結果說明", "complete": "完成摘要",
}


def activity_step(kind, status, detail, metadata=None):
    # Only application-owned steps and computed metadata are recorded, never
    # model reasoning, prompts, raw provider responses, SQL, or local paths.
    if kind not in ACTIVITY_LABELS or status not in {"running", "completed", "failed", "cancelled"}:
        raise ValueError("Invalid execution activity")
    return {"kind": kind, "status": status, "detail": detail, "metadata": metadata or {}}


class RunStore:
    def __init__(self, sessions):
        self.sessions = sessions

    def recover_interrupted(self):
        # The local API runs one process. A restarted process owns no old model runs.
        with self.sessions() as db:
            for activity in db.scalars(select(Activity).join(Message).where(
                Message.status.in_(ACTIVE), Activity.status == "running",
            )):
                activity.status = "failed"
                activity.finished_at = utcnow()
                activity.detail = "服務已重新啟動，這個步驟未完成。"
            for message in db.scalars(select(Message).where(Message.status.in_(ACTIVE))):
                message.status = "failed"
                message.error = "服務已重新啟動，這次分析中斷。請重新提問。"
            for conversation in db.scalars(select(Conversation).where(Conversation.active_message_id.is_not(None))):
                conversation.active_message_id = None
            db.commit()

    def transition(self, message_id, status, *, content=None, board=None, followups=None, error=None, activities=(), result=None):
        with self.sessions() as db:
            message = db.get(Message, message_id)
            if not message or message.status not in ACTIVE:
                return
            message.status = status
            if content is not None:
                message.content = content
            if board is not None:
                message.board = board
            if followups is not None:
                message.followups = followups
            message.error = error
            if result is not None:
                saved = db.get(AssistantResult, message_id)
                if saved is None:
                    saved = AssistantResult(message_id=message_id)
                    db.add(saved)
                saved.presentation = result["presentation"]
                saved.plan = result.get("plan")
                saved.facts = result.get("facts", {})
            # The message and its actual phase transition become visible in one
            # transaction. Six allowed kinds plus this unique key bound history.
            steps = {item.kind: item for item in db.scalars(select(Activity).where(Activity.message_id == message_id))}
            for update in activities:
                kind = update["kind"]
                item = steps.get(kind)
                if item is None:
                    item = Activity(id=str(uuid4()), message_id=message_id, kind=kind,
                                    position=list(ACTIVITY_LABELS).index(kind), label=ACTIVITY_LABELS[kind],
                                    started_at=utcnow())
                    steps[kind] = item
                    db.add(item)
                elif item.status != "running":
                    continue  # Finished observations cannot be rewritten later.
                item.status = update["status"]
                item.finished_at = utcnow() if item.status != "running" else None
                item.detail = update["detail"][:600]
                item.activity_metadata = update["metadata"]
            if status in {"failed", "cancelled"}:
                for item in steps.values():
                    if item.status == "running":
                        item.status = status
                        item.finished_at = utcnow()
                        item.detail = (error or "使用者已停止這次分析，這個步驟未完成。")[:600]
            conversation = db.get(Conversation, message.conversation_id)
            conversation.updated_at = utcnow()
            if status not in ACTIVE and conversation.active_message_id == message_id:
                conversation.active_message_id = None
            db.commit()

    def context(self, message_id):
        from .analytics import get_catalog
        with self.sessions() as db:
            message = db.get(Message, message_id)
            conversation = db.get(Conversation, message.conversation_id)
            messages = list(db.scalars(select(Message).where(
                Message.conversation_id == conversation.id,
                Message.id != message_id,
                Message.status.in_(("completed", "failed", "cancelled")),
            ).order_by(Message.position.desc()).limit(40)))
            messages.reverse()
            results = {item.message_id: item for item in db.scalars(select(AssistantResult).where(
                AssistantResult.message_id.in_([item.id for item in messages]))) } if messages else {}
            trusted = []
            previous_plan = None
            for item in reversed(messages):
                saved = results.get(item.id)
                if item.role != "assistant":
                    continue
                # A cached answer may narrow the selected dimension while using
                # an earlier computation. Persist the focus, not duplicate facts.
                if previous_plan is None and saved and saved.plan and item.status == "completed":
                    previous_plan = saved.plan
                facts = saved.facts if saved and saved.facts else computed_facts(item.board) if item.board else None
                if not facts:
                    continue
                plan = saved.plan if saved and saved.plan else legacy_plan(item.board) if item.board else None
                if previous_plan is None:
                    previous_plan = plan
                trusted.append({"message_id": item.id, "facts": context_facts(facts)})
                if len(trusted) == 3:
                    break
            history = [{"role": item.role, "content": item.content[:3500]} for item in messages[-10:] if item.status == "completed"]
            previous_query = {"periods": previous_plan["periods"], "ponds": previous_plan.get("ponds", [])} if previous_plan else None
            return {
                "catalog": get_catalog(db, demo=conversation.demo),
                "demo": conversation.demo,
                "history": history,
                "previous_query": previous_query,
                "previous_plan": previous_plan,
                "previous_dimensions": selected_dimensions(previous_plan),
                "trusted_results": trusted,
            }
