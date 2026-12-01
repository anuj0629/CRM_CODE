"""AI features: rules provider end-to-end, toolbox guardrails, approval flow, and the Claude provider loop
driven by a scripted fake client (no network, no API key)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.ai.base import AIProviderError
from app.ai.claude_provider import FALLBACK_BETA, ClaudeProvider
from app.ai.schemas import InsightBrief, NextAction
from app.ai.tools import TOOL_DEFINITIONS, AgentToolbox
from app.models import AIProposal, AIRun, Communication, Customer, FollowUp
from tests.conftest import error_code


def usage(i=100, o=50):
    return SimpleNamespace(input_tokens=i, output_tokens=o)


def tool_use(id_, name, input_):
    return SimpleNamespace(type="tool_use", id=id_, name=name, input=input_)


def text(t):
    return SimpleNamespace(type="text", text=t)


class FakeMessages:
    def __init__(self, script=None, parsed=None, stop_reason="end_turn"):
        self.script = list(script or [])
        self.parsed = parsed
        self.stop_reason = stop_reason
        self.calls: list[dict] = []

    def create(self, **kwargs):
        # Snapshot the conversation as it was at call time (the provider keeps appending to the same list).
        self.calls.append({**kwargs, "messages": list(kwargs["messages"])})
        return self.script.pop(0)

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(stop_reason=self.stop_reason, parsed_output=self.parsed, usage=usage(), model="m")


def fake_client(messages: FakeMessages):
    return SimpleNamespace(beta=SimpleNamespace(messages=messages))


def reply(stop, *content):
    return SimpleNamespace(stop_reason=stop, content=list(content), usage=usage(), model="claude-opus-5-5")


# ---------------------------------------------------------------- rules provider through the API
class TestRulesProviderViaApi:
    def test_status_is_labelled(self, staff):
        status = staff.get("/api/v1/ai/status").json()
        assert status == {"provider": "rules", "model": None, "live": False,
                          "label": "Rules-based fallback (no ANTHROPIC_API_KEY set)"}

    def test_insight_is_stored_and_labelled(self, staff, imported, db):
        lapsed = db.query(Customer).filter_by(lifecycle_stage="lapsed").first()
        resp = staff.post(f"/api/v1/customers/{lapsed.id}/insights")
        assert resp.status_code == 200
        body = resp.json()
        assert body["provider"] == "rules" and body["model"] is None
        assert body["brief"]["risk_level"] == "high"
        assert set(body["brief"]["suggested_tags"]) <= {"VIP", "Needs attention", "Win-back"}
        latest = staff.get(f"/api/v1/customers/{lapsed.id}/insights/latest").json()
        assert latest["run_id"] == body["run_id"]

    def test_latest_insight_none_and_unknown_customer(self, staff, imported, db):
        c = db.query(Customer).first()
        assert staff.get(f"/api/v1/customers/{c.id}/insights/latest").json() is None
        assert staff.post("/api/v1/customers/99999/insights").status_code == 404

    def test_agent_creates_pending_proposals_and_logs_tools(self, staff, imported, db):
        resp = staff.post("/api/v1/ai/follow-up-agent/run", json={"max_customers": 4})
        assert resp.status_code == 200, resp.text
        run = resp.json()
        assert run["provider"] == "rules" and run["status"] == "succeeded"
        assert run["proposals_count"] >= 1 and all(p["status"] == "pending" for p in run["proposals"])
        assert {p["action_type"] for p in run["proposals"]} >= {"create_follow_up", "draft_message"}  # round-robin
        assert any(c["tool"] == "find_customers" for c in run["tool_calls"])
        db.rollback()
        assert db.query(FollowUp).count() == 0  # nothing executed without approval
        assert db.query(Communication).count() == 0
        pending = staff.get("/api/v1/ai/proposals").json()
        assert pending["total"] == run["proposals_count"]

    def test_approve_and_reject(self, staff, imported, db):
        staff.post("/api/v1/ai/follow-up-agent/run", json={"max_customers": 10})
        proposals = staff.get("/api/v1/ai/proposals").json()["items"]
        by_type = {}
        for p in proposals:
            by_type.setdefault(p["action_type"], p)
        assert {"create_follow_up", "draft_message"} <= set(by_type)

        fu = staff.post(f"/api/v1/ai/proposals/{by_type['create_follow_up']['id']}/approve").json()
        db.rollback()  # end the test session's read snapshot so it sees rows committed by the API
        assert fu["status"] == "executed" and db.get(FollowUp, fu["result"]["follow_up_id"]).source == "ai"

        draft = staff.post(f"/api/v1/ai/proposals/{by_type['draft_message']['id']}/approve").json()
        db.rollback()
        comm = db.get(Communication, draft["result"]["communication_id"])
        assert comm.status == "draft"  # approved drafts are saved, never "sent"

        if "add_tag" in by_type:
            tagged = staff.post(f"/api/v1/ai/proposals/{by_type['add_tag']['id']}/approve").json()
            assert tagged["status"] == "executed"

        remaining = staff.get("/api/v1/ai/proposals").json()["items"]
        rejected = staff.post(f"/api/v1/ai/proposals/{remaining[0]['id']}/reject", json={"reason": "Not now"})
        assert rejected.json()["status"] == "rejected"
        again = staff.post(f"/api/v1/ai/proposals/{remaining[0]['id']}/approve")
        assert again.status_code == 409 and error_code(again) == "proposal_not_pending"

    def test_runs_listing(self, staff, imported):
        staff.post("/api/v1/ai/follow-up-agent/run", json={"max_customers": 2})
        runs = staff.get("/api/v1/ai/runs", params={"kind": "follow_up_agent"}).json()
        assert runs["total"] == 1
        assert staff.get(f"/api/v1/ai/runs/{runs['items'][0]['id']}").json()["tool_calls"]


# ---------------------------------------------------------------- toolbox guardrails
class TestToolbox:
    @pytest.fixture
    def toolbox(self, db, imported):
        run = AIRun(kind="follow_up_agent", provider="claude", status="running")
        db.add(run)
        db.commit()
        return AgentToolbox(db, run.id, max_proposals=2)

    def test_tool_schemas_are_strict(self):
        for tool in TOOL_DEFINITIONS:
            assert tool["strict"] is True
            assert tool["input_schema"]["additionalProperties"] is False
            assert set(tool["input_schema"]["required"]) == set(tool["input_schema"]["properties"])
        assert not any("woo" in t["name"] or "send" in t["name"] for t in TOOL_DEFINITIONS)

    def test_rejects_unknown_tool_extra_fields_and_out_of_range(self, toolbox):
        assert toolbox.execute("delete_customer", {})[1] is True
        result, err = toolbox.execute("find_customers", {"segment": "at_risk", "limit": 50})
        assert err and result["error"] == "invalid_input"
        _, err = toolbox.execute("find_customers", {"segment": "at_risk", "limit": 5, "sql": "DROP TABLE"})
        assert err
        _, err = toolbox.execute("propose_follow_up", {"customer_id": 1, "title": "Call", "due_in_days": 90,
                                                       "notes": "", "rationale": "Because"})
        assert err
        assert all("tool" in c and "ok" in c and "ms" in c for c in toolbox.calls)

    def test_business_rules(self, toolbox, db):
        cid = db.query(Customer).first().id
        assert toolbox.execute("propose_tag", {"customer_id": cid, "tag": "Platinum",
                                               "rationale": "High spend"})[1] is True
        assert toolbox.execute("get_customer_profile", {"customer_id": 99999})[1] is True
        ok, err = toolbox.execute("propose_follow_up", {"customer_id": cid, "title": "Check in", "due_in_days": 3,
                                                        "notes": "", "rationale": "Last order long ago"})
        assert not err and ok["status"] == "pending_human_approval"
        dup, err = toolbox.execute("propose_follow_up", {"customer_id": cid, "title": "Again", "due_in_days": 3,
                                                         "notes": "", "rationale": "Duplicate attempt"})
        assert err and "pending proposal" in dup["error"]
        toolbox.execute("propose_draft_message", {"customer_id": cid, "channel": "email", "subject": "Hi",
                                                  "body": "Hello!", "rationale": "Win-back attempt"})
        capped, err = toolbox.execute("propose_tag", {"customer_id": cid, "tag": "VIP", "rationale": "Big spender"})
        assert err and "limit" in capped["error"]

    def test_profile_contains_no_contact_details(self, toolbox, db):
        customer = db.query(Customer).filter(Customer.email.isnot(None), Customer.phone.isnot(None)).first()
        profile, _ = toolbox.execute("get_customer_profile", {"customer_id": customer.id})
        dumped = str(profile)
        assert customer.email not in dumped and customer.phone not in dumped and customer.last_name not in dumped


# ---------------------------------------------------------------- Claude provider (scripted fake client)
class TestClaudeProvider:
    def test_agent_loop_executes_tools_and_stops(self, db, imported):
        at_risk = db.query(Customer).filter_by(lifecycle_stage="at_risk").first()
        messages = FakeMessages(script=[
            reply("tool_use", text("Looking for customers."),
                  tool_use("t1", "find_customers", {"segment": "at_risk", "limit": 3})),
            reply("tool_use", tool_use("t2", "get_customer_profile", {"customer_id": at_risk.id}),
                  tool_use("t3", "propose_follow_up", {"customer_id": at_risk.id, "title": "Call to check in",
                                                       "due_in_days": 2, "notes": "",
                                                       "rationale": "No order for over 90 days."})),
            reply("end_turn", text("Proposed one follow-up for an at-risk customer.")),
        ])
        provider = ClaudeProvider("key", "claude-opus-5-5", client=fake_client(messages))
        run = AIRun(kind="follow_up_agent", provider="claude", status="running")
        db.add(run)
        db.commit()
        toolbox = AgentToolbox(db, run.id, max_proposals=5)
        outcome = provider.run_follow_up_agent(toolbox, max_customers=3)
        assert outcome.turns == 3 and "Proposed one follow-up" in outcome.summary
        assert outcome.input_tokens == 300
        assert db.query(AIProposal).filter_by(ai_run_id=run.id).count() == 1
        first = messages.calls[0]
        assert first["fallbacks"] == "default" and first["betas"] == [FALLBACK_BETA]
        assert first["output_config"] == {"effort": "medium"} and "tool_choice" not in first
        results = messages.calls[2]["messages"][-1]["content"]  # both tool results in ONE user message
        assert [r["tool_use_id"] for r in results] == ["t2", "t3"]

    def test_agent_turn_limit(self, db, imported):
        loop = [reply("tool_use", tool_use(f"t{i}", "find_customers", {"segment": "lapsed", "limit": 1}))
                for i in range(3)]
        provider = ClaudeProvider("key", "m", max_turns=3, client=fake_client(FakeMessages(script=loop)))
        outcome = provider.run_follow_up_agent(AgentToolbox(db, 1, 5), max_customers=1)
        assert outcome.stopped_reason == "turn_limit"

    def test_agent_refusal_marks_run_failed(self, app, staff, imported):
        provider = ClaudeProvider("key", "m", client=fake_client(FakeMessages(script=[reply("refusal")])))
        app.state.ai_provider = provider
        run = staff.post("/api/v1/ai/follow-up-agent/run", json={"max_customers": 2}).json()
        assert run["status"] == "failed" and "declined" in run["error"] and run["provider"] == "claude"

    def test_insight_parse_and_failures(self, app, staff, imported, db):
        brief = InsightBrief(summary="Loyal buyer.", risk_level="low", risk_reason="Recent orders.",
                             signals=["5 orders"] * 8,
                             next_best_actions=[NextAction(action="thank_you", priority="high", description="x")] * 5,
                             suggested_tags=["vip", "Made Up Tag"])
        messages = FakeMessages(parsed=brief)
        app.state.ai_provider = ClaudeProvider("key", "claude-opus-5-5", client=fake_client(messages))
        customer = db.query(Customer).filter(Customer.order_count > 0).first()
        body = staff.post(f"/api/v1/customers/{customer.id}/insights").json()
        assert body["provider"] == "claude"
        assert body["brief"]["suggested_tags"] == ["VIP"]          # only allowed tags survive
        assert len(body["brief"]["signals"]) == 5 and len(body["brief"]["next_best_actions"]) == 3
        assert messages.calls[0]["output_format"] is InsightBrief
        user_payload = messages.calls[0]["messages"][0]["content"]
        assert customer.email not in user_payload                   # data minimisation

        app.state.ai_provider = ClaudeProvider("key", "m", client=fake_client(
            FakeMessages(parsed=None, stop_reason="refusal")))
        resp = staff.post(f"/api/v1/customers/{customer.id}/insights")
        assert resp.status_code == 502 and error_code(resp) == "ai_unavailable"
        db.rollback()
        assert db.query(AIRun).filter_by(kind="insight", status="failed").count() == 1

    def test_no_fallback_params_when_disabled(self):
        messages = FakeMessages(parsed=InsightBrief(summary="s", risk_level="low", risk_reason="r", signals=[],
                                                    next_best_actions=[], suggested_tags=[]))
        ClaudeProvider("k", "m", use_fallbacks=False, client=fake_client(messages)).generate_insight({"x": 1})
        assert "fallbacks" not in messages.calls[0] and "betas" not in messages.calls[0]

    def test_translates_sdk_errors(self):
        import anthropic

        err = anthropic.APIConnectionError(request=__import__("httpx").Request("POST", "https://api.anthropic.com"))
        assert isinstance(ClaudeProvider._translate(err), AIProviderError)
        assert "network" in str(ClaudeProvider._translate(err))
