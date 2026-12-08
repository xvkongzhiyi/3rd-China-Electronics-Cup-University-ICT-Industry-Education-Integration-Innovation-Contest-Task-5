from datetime import datetime
import json

from fastapi.testclient import TestClient
import httpx
import pytest

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.main import app
from app.models import DatasetBatch, DocumentFragment, LineItem, OrganizationAlias, ProcurementPackage, SourceDocument
from app.api.routes import ask as ask_route
from app.services.ask_intent import ModelDecision, QueryPlan, model_plan
from test_analytics import add_org, add_package, seeded_session


@pytest.fixture
def workspace():
    db, ids = seeded_session()
    packages = db.query(ProcurementPackage).order_by(ProcurementPackage.id).all()
    packages[0].project.source_uuid = "t20260615_12"
    packages[0].project.raw_name = "设备采购项目"
    packages[1].project.published_at = datetime(2026, 7, 3)
    packages[1].project.raw_name = "服务采购项目"
    packages[2].award_amount_fen = 30_000
    item = db.query(LineItem).one()
    item.category = "设备"
    item.brand_raw = "示例牌"
    item.model_raw = "X1"
    db.add(LineItem(package_id=packages[0].id, raw_name="设备需求", record_type="requirement", total_price_fen=999_000))
    db.add(OrganizationAlias(organization_id=ids["a"], raw_name="甲方简称", normalized_name="甲方简称", approved=True))
    source = SourceDocument(batch_id=ids["batch1"], source_uuid="t20260615_12", kind="html", filename="公告.html",
                            sha256="x"*64, size=100, parse_status="parsed")
    db.add(source)
    db.flush()
    fragment = DocumentFragment(document_id=source.id, text="设备采购公告")
    db.add(fragment)
    db.commit()
    ids["fragment"] = fragment.id
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None)
    try:
        yield TestClient(app), db, ids
    finally:
        app.dependency_overrides.clear()
        db.close()


def ask(client, ids, question, **data):
    reply = client.post("/api/v1/ask", json={"batch_id":ids["batch1"], "question":question, **data})
    assert reply.status_code == 200, reply.text
    return reply.json()


def test_answer_counts_and_source_from_selected_batch(workspace):
    client, _, ids = workspace
    result = ask(client, ids, "当前批次有多少个项目？")
    assert result["planner"] == "rules"
    assert result["message"] == "符合条件的项目共 3 个。"
    assert result["answer"]["sources"][0]["evidence_id"] == ids["fragment"]
    assert client.get(f'/api/v1/evidence/{ids["fragment"]}').json()["text"] == "设备采购公告"
    other = ask(client, ids, "当前批次有多少个项目？", batch_id=ids["batch2"])
    assert "1 个" in other["message"]
    assert other["answer"]["sources"] == []


def test_monthly_deduplicates_package_amounts_and_reuses_the_intent(workspace):
    client, _, ids = workspace
    total = ask(client, ids, "本批次成交金额是多少？")
    assert "600.00 元" in total["message"]
    result = ask(client, ids, "按月统计成交金额")
    assert result["answer"]["tables"][0]["rows"] == [
        {"month":"2026-06","amount":10000,"count":1},
        {"month":"2026-07","amount":20000,"count":1},
    ]
    follow = ask(client, ids, "只看 2026 年 6 月", context=result["context"])
    assert follow["answer"]["tables"][0]["rows"] == [{"month":"2026-06","amount":10000,"count":1}]
    assert follow["context"]["plan"]["intent"] == "monthly_awards"
    assert "2026-06-01" in follow["interpretation"]


def test_handles_ambiguous_names_and_rejects_out_of_batch_selection(workspace):
    client, _, ids = workspace
    prompt = "【采购单位】的供应商按中标次数排行"
    prompt = prompt.replace("【","“").replace("】","”")
    answer = ask(client, ids, prompt)
    assert answer["status"] == "clarify"
    assert len(answer["options"]) == 2
    assert answer["option_slot"] == 0
    invalid = ask(client, ids, prompt, pending=answer["context"], selections=[9999])
    assert invalid["status"] == "clarify"
    valid = ask(client, ids, prompt, pending=answer["context"], selections=[ids["p"]])
    assert valid["status"] == "answered"
    assert "采购单位P" in valid["interpretation"]
    assert {r["name"] for r in valid["answer"]["tables"][0]["rows"]} == {"供应商A","供应商B"}
    narrow = ask(client, ids, "前 1 名", context=valid["context"])
    assert len(narrow["answer"]["tables"][0]["rows"]) == 1


@pytest.mark.parametrize(("question", "intent"), [
    ("采购单位P的高频投标主体前3", "frequent_bidders"),
    ("甲方简称有哪些同场投标主体", "co_bidders"),
    ("供应商A和供应商B的共同采购单位有哪些？", "common_purchasers"),
    ("供应商A和供应商B共同投标的项目", "joint_bids"),
    ("按采购单位统计项目数", "top_purchasers"),
    ("中标金额前5的供应商有哪些？", "top_suppliers"),
    ("按品目统计实际成交标的", "categories"),
    ("查找“设备”的成交标的", "items"),
    ("查找“设备”的项目", "projects"),
    ("“设备采购项目”的中标结果", "project_awards"),
])
def test_native_intents_return_nonempty_database_results(workspace, question, intent):
    client, _, ids = workspace
    answer = ask(client, ids, question)
    assert answer["status"] == "answered", answer
    assert answer["context"]["plan"]["intent"] == intent
    assert answer["answer"]["tables"][0]["rows"]
    if intent == "items":
        assert [r["name"] for r in answer["answer"]["tables"][0]["rows"]] == ["设备X"]


def test_empty_invalid_and_unpublishable_data(workspace):
    client, db, ids = workspace
    assert ask(client, ids, "哪个最多？")["status"] == "clarify"
    assert ask(client, ids, "2026年13月有几个项目？")["status"] == "clarify"
    assert ask(client, ids, '查找“设备%”的成交标的')["answer"]["tables"][0]["rows"] == []
    assert client.post("/api/v1/ask", json={"batch_id":-1,"question":"查总额"}).status_code == 422
    assert client.post("/api/v1/ask", json={"batch_id":9999,"question":"查总额"}).status_code == 404
    db.add(DatasetBatch(id=999, name="进行中", status="processing"))
    db.commit()
    assert client.post("/api/v1/ask", json={"batch_id":999,"question":"查总额"}).status_code == 409


def test_configured_model_only_supplies_a_structured_plan(monkeypatch):
    captured = []
    original = httpx.Client

    def respond(request):
        body = json.loads(request.content)
        captured.append(body)
        plan = {"intent":"award_total"} if len(captured) == 1 else {"intent":"projects","term":"凭空捏造"}
        data = {"plan":plan,"clarification":None}
        return httpx.Response(200,json={"choices":[{"message":{"content":json.dumps(data)}}]})

    monkeypatch.setattr(httpx, "Client", lambda **kwargs: original(transport=httpx.MockTransport(respond), **kwargs))
    settings = Settings(_env_file=None, model_api_key="test",model_base_url="https://local.test",model_name="deepseek-test")
    assert model_plan(settings, "整体花了多少", None).plan.intent == "award_total"
    assert model_plan(settings, "查采购", None) is None
    assert json.loads(captured[0]["messages"][1]["content"]) == {"question":"整体花了多少","prior":None}


def test_model_is_first_and_can_ask_for_clarification(workspace, monkeypatch):
    client, _, ids = workspace
    settings = Settings(_env_file=None,model_provider="codex_cli",model_name="gpt-test")
    app.dependency_overrides[get_settings] = lambda: settings
    calls = []

    def decide(received, question, prior):
        assert received is settings
        calls.append((question,prior))
        if len(calls) == 1:
            return ModelDecision(plan=QueryPlan(intent="project_count"))
        return ModelDecision(clarification="你想按项目数量还是按成交金额排名？")

    def rules_should_not_run(*args):
        pytest.fail("A valid model response was available")

    monkeypatch.setattr(ask_route,"model_plan",decide)
    monkeypatch.setattr(ask_route,"rule_plan",rules_should_not_run)
    first = ask(client,ids,"当前批次有多少个项目？")
    assert first["planner"] == "model" and first["model_name"] == "gpt-test"
    assert first["message"] == "符合条件的项目共 3 个。"
    second = ask(client,ids,"哪个最多？",context=first["context"])
    assert second["status"] == "clarify" and second["planner"] == "model"
    assert second["answer"] is None
    assert calls[1][1].intent == "project_count"


def test_unavailable_model_reports_fallback(workspace,monkeypatch):
    client, _, ids = workspace
    app.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None,model_provider="codex_cli",model_name="gpt-test",
    )
    monkeypatch.setattr(ask_route,"model_plan",lambda *args:None)
    result = ask(client,ids,"当前批次有多少个项目？")
    assert result["status"] == "answered"
    assert result["planner"] == "rules_fallback"
    assert result["model_name"] is None
