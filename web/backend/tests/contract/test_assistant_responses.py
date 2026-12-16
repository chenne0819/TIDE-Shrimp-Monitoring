from uuid import uuid4

from app.assistant.analytics import build_board, get_catalog
from app.assistant.models import Conversation, Message


def test_every_assistant_success_has_a_concrete_response_model(client):
    schema = client.app.openapi()
    found = {}
    for path, methods in schema["paths"].items():
        if path.startswith("/api/assistant/"):
            for method, operation in methods.items():
                for status, response in operation["responses"].items():
                    if status.startswith("2"):
                        found[path, method] = response["content"]["application/json"]["schema"]["$ref"].split("/")[-1]
    assert sorted(found.values()) == sorted([
        "AssistantCapabilities", "AssistantConversation", "ConversationList", "AssistantDetail",
        "AssistantMessage", "AssistantMessage",
    ])
    assert schema["components"]["schemas"]["AssistantMessage"]["properties"]["board"]["anyOf"][0]["$ref"].endswith("/AnalysisBoard")


def test_full_computed_board_and_catalog_survive_response_serialization(client):
    period = {"id": "p", "label": "test", "start_date": "2026-09-01", "end_date": "2026-09-20"}
    chart = dict(type="histogram", title="test", metric="length_mm", secondary_metric=None, group_by="period")
    stat = dict(method="descriptive", metric="width_mm", group_by="period", unit="track")
    with client.app.state.sessions.begin() as db:
        catalog = get_catalog(db, demo=True)
        board = build_board(db, dict(title="test", periods=[period], ponds=[], charts=[chart], statistics=[stat]), demo=True)
        cid = str(uuid4())
        db.add(Conversation(id=cid, demo=True))
        db.flush()
        db.add(Message(id=str(uuid4()), conversation_id=cid, request_id=str(uuid4()), position=0,
                       role="assistant", status="completed", board=board))
    capabilities = client.get("/api/assistant/capabilities?demo=true").json()
    assert {key: capabilities[key] for key in catalog} == catalog
    detail = client.get(f"/api/assistant/conversations/{cid}").json()
    assert detail["messages"][0]["board"] == board


def test_description_only_chart_remains_readable_without_fabricated_data(client):
    cid = client.post("/api/assistant/conversations", json={}).json()["id"]
    legacy = {
        "id": "old", "title": "archived", "demo": False, "query": {"periods": [], "ponds": []},
        "charts": [{"description": "only a caption remains"}], "warnings": [], "sources": [],
        "total_jobs": 1, "total_tracks": 3,
    }
    with client.app.state.sessions.begin() as db:
        db.add(Message(id=str(uuid4()), conversation_id=cid, request_id=str(uuid4()), position=0,
                       role="assistant", status="completed", board=legacy))
    detail = client.get(f"/api/assistant/conversations/{cid}").json()
    assert detail["messages"][0]["board"] == legacy
