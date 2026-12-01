"""Deterministic, rules-based fallback used when no ANTHROPIC_API_KEY is configured.

It produces the same output shapes as Claude and drives the agent toolbox the same way, so validation,
logging and the human-approval flow are identical. Everything it produces is stored with
provider="rules" and labelled "Rules-based" in the UI. It is never presented as Claude output.
"""

from __future__ import annotations

from app.ai.base import AgentOutcome, ProviderResult
from app.ai.schemas import InsightBrief, NextAction
from app.ai.tools import AgentToolbox

VIP_THRESHOLD_CENTS = 50_000

_STAGE_TEXT = {
    "lead": "has not placed a paid order yet",
    "new": "placed their first order recently",
    "active": "is buying regularly",
    "loyal": "is a repeat buyer and one of the store's most valuable relationships",
    "at_risk": "has not ordered for a while and may be drifting away",
    "lapsed": "has not ordered in over six months",
}


class RulesProvider:
    name = "rules"
    model: str | None = None

    def generate_insight(self, context: dict) -> ProviderResult[InsightBrief]:
        c = context["customer"]
        stage = c["lifecycle_stage"]
        days = c.get("days_since_last_order")
        n = c["paid_order_count"]
        problems = c.get("refunded_cancelled_or_failed_recent_orders", 0)
        overdue = [f for f in context.get("open_follow_ups", []) if f.get("overdue")]

        risk = {"lapsed": "high", "at_risk": "high" if n >= 3 else "medium", "lead": "medium"}.get(stage, "low")
        if problems >= 2 and risk == "low":
            risk = "medium"
        reason = {
            "high": f"No order in {days} days." if days is not None else "Long gap since the last order.",
            "medium": "Never purchased yet." if stage == "lead" else "Engagement is slowing down.",
            "low": "Recent, healthy purchase activity.",
        }[risk]
        if problems >= 2:
            reason += f" {problems} recent orders were refunded, cancelled or failed."

        signals = [f"{n} paid orders totalling {c['total_spent']}"]
        if days is not None:
            signals.append(f"Last order {days} days ago")
        if n:
            signals.append(f"Average order value {c['average_order_value']}")
        signals.append(f"Customer since {c['customer_since']}")
        if problems:
            signals.append(f"{problems} refunded/cancelled/failed orders in recent history")
        if overdue:
            signals.append(f"{len(overdue)} overdue follow-up(s)")

        actions = self._actions(stage, days, context)
        allowed = set(context.get("allowed_tags", []))
        existing = set(c.get("existing_tags", []))
        wanted = []
        if c.get("total_spent_cents", 0) >= VIP_THRESHOLD_CENTS:
            wanted.append("VIP")
        if stage == "lapsed":
            wanted.append("Win-back")
        if stage == "at_risk":
            wanted.append("Needs attention")
        tags = [t for t in wanted if t in allowed and t not in existing]

        if n == 0:
            summary = (f"{c['first_name']} has been a customer since {c['customer_since']} "
                       "but has not placed a paid order yet.")
        else:
            summary = (f"{c['first_name']} {_STAGE_TEXT.get(stage, 'is a customer')}, with {n} paid "
                       f"order{'s' if n != 1 else ''} worth {c['total_spent']} since {c['customer_since']}.")
        if overdue:
            summary += f" There {'is' if len(overdue) == 1 else 'are'} {len(overdue)} overdue follow-up(s)."
        brief = InsightBrief(summary=summary, risk_level=risk, risk_reason=reason, signals=signals[:5],
                             next_best_actions=actions[:3], suggested_tags=tags)
        return ProviderResult(value=brief, model=None)

    @staticmethod
    def _actions(stage: str, days: int | None, context: dict) -> list[NextAction]:
        top_item = next((i.split(" x")[0] for o in context.get("orders", []) for i in o.get("items", [])), None)
        table = {
            "lead": [NextAction(action="email", priority="medium",
                                description="Send a welcome e-mail with a small first-order incentive.")],
            "new": [NextAction(action="thank_you", priority="high",
                               description="Send a thank-you note and ask how the first order went."),
                    NextAction(action="upsell", priority="low",
                               description=f"Recommend accessories that go with {top_item or 'their purchase'}.")],
            "active": [NextAction(action="check_in", priority="medium",
                                  description="Check in about recent purchases and upcoming needs.")],
            "loyal": [NextAction(action="thank_you", priority="high",
                                 description="Thank them personally for their continued business."),
                      NextAction(action="offer_discount", priority="medium",
                                 description="Offer early access or a small loyalty discount (max 10%).")],
            "at_risk": [NextAction(action="call", priority="high",
                                   description=f"Call to check in: no order in {days} days."),
                        NextAction(action="offer_discount", priority="medium",
                                   description="Offer a modest comeback discount (max 10%).")],
            "lapsed": [NextAction(action="email", priority="high",
                                  description="Send a friendly win-back e-mail highlighting new arrivals."),
                       NextAction(action="offer_discount", priority="medium",
                                  description="Include a time-limited 10% comeback code.")],
        }
        actions = list(table.get(stage, []))
        if any(f.get("overdue") for f in context.get("open_follow_ups", [])):
            actions.insert(0, NextAction(action="resolve_issue", priority="high",
                                         description="Complete the overdue follow-up first."))
        return actions or [NextAction(action="check_in", priority="low", description="Check in when convenient.")]

    # ---------------------------------------------------------------- agent
    def run_follow_up_agent(self, toolbox: AgentToolbox, max_customers: int) -> AgentOutcome:
        # Gather candidates per segment, then take them round-robin, so one sweep covers at-risk, lapsed
        # and loyal customers instead of using the whole proposal budget on the first segment.
        queues: list[tuple[str, list[dict]]] = []
        for segment in ("at_risk", "lapsed", "loyal_no_recent_contact"):
            found, err = toolbox.execute("find_customers", {"segment": segment, "limit": 20})
            if not err:
                eligible = [c for c in found["customers"] if not c["open_follow_ups"] and not c["pending_proposals"]]
                queues.append((segment, eligible))
        reviewed = 0
        while reviewed < max_customers and any(q for _, q in queues):
            for segment, queue in queues:
                if not queue or reviewed >= max_customers:
                    continue
                c = queue.pop(0)
                profile, err = toolbox.execute("get_customer_profile", {"customer_id": c["customer_id"]})
                if err:
                    continue
                reviewed += 1
                self._propose_for(toolbox, segment, c, profile)
        summary = (f"Rules-based sweep reviewed {reviewed} customer(s) and created "
                   f"{toolbox.proposals_created} proposal(s) for human approval.")
        return AgentOutcome(summary=summary, model=None, turns=1, stopped_reason="completed")

    @staticmethod
    def _propose_for(toolbox: AgentToolbox, segment: str, c: dict, profile: dict) -> None:
        cid, name, days = c["customer_id"], c["first_name"], c["days_since_last_order"]
        allowed = set(profile.get("allowed_tags", []))
        tags = set(profile["customer"].get("existing_tags", []))
        if segment == "at_risk":
            toolbox.execute("propose_follow_up", {
                "customer_id": cid, "title": f"Check in with {name}: no order in {days} days", "due_in_days": 3,
                "notes": "Ask about their last purchase and mention new arrivals.",
                "rationale": f"At risk: last order {days} days ago after {c['paid_order_count']} paid order(s)."})
            if "Needs attention" in allowed and "Needs attention" not in tags:
                toolbox.execute("propose_tag", {"customer_id": cid, "tag": "Needs attention",
                                                "rationale": f"No order in {days} days."})
        elif segment == "lapsed":
            toolbox.execute("propose_draft_message", {
                "customer_id": cid, "channel": "email", "subject": "We miss you at the store",
                "body": (f"Hi {name},\n\nIt's been a while since your last visit, and we've added new trail gear "
                         "since then. Here's 10% off your next order if you'd like to take a look.\n\n"
                         "Best wishes,\nThe StoreLink team"),
                "rationale": f"Lapsed: last order {days} days ago."})
        elif "VIP" in allowed and "VIP" not in tags:
            toolbox.execute("propose_tag", {
                "customer_id": cid, "tag": "VIP",
                "rationale": f"Loyal customer with {c['paid_order_count']} paid orders ({c['total_spent']})."})
        else:
            toolbox.execute("propose_follow_up", {
                "customer_id": cid, "title": f"Thank-you call to {name}", "due_in_days": 7, "notes": "",
                "rationale": f"Loyal customer ({c['paid_order_count']} orders) with no contact in 30 days."})
