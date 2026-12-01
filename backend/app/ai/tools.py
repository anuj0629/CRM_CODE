"""The Follow-up Agent's toolbox: the ONLY things the agent can do.

- Read-only tools: find_customers, get_customer_profile, get_order_history, get_communications.
- Proposal tools: propose_follow_up, propose_tag, propose_draft_message. These only insert a PENDING row
  into ai_proposals. A human must approve it before anything changes.
- There is no tool that writes to WooCommerce, sends a message or edits a customer.
- Every input is validated with Pydantic (extra fields forbidden, lengths/ranges enforced), on top of the
  strict JSON schemas sent to the model. Every call is logged, including failures.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.ai.context import build_customer_context, communication_history, order_history
from app.ai.schemas import (
    CustomerIdIn,
    FindCustomersIn,
    HistoryIn,
    ProposeDraftIn,
    ProposeFollowUpIn,
    ProposeTagIn,
)
from app.core.database import utcnow
from app.core.logging import redact
from app.domain.money import from_cents
from app.models import AIProposal, Communication, Customer, FollowUp, Tag
from app.models.enums import FollowUpStatus, LifecycleStage, ProposalAction, ProposalStatus


class ToolError(Exception):
    """A tool refused the request. The message is returned to the model as an error result."""


def _obj(properties: dict, required: list[str]) -> dict:
    return {"type": "object", "properties": properties, "required": required, "additionalProperties": False}


_INT = {"type": "integer"}
_STR = {"type": "string"}

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "find_customers",
        "description": "List customers in a segment who may need attention. limit must be 1-20. "
                       "Each result shows open follow-ups and pending proposals; skip customers that have either.",
        "input_schema": _obj({"segment": {"type": "string", "enum": ["at_risk", "lapsed", "loyal_no_recent_contact",
                                                                      "overdue_follow_ups"]},
                              "limit": _INT}, ["segment", "limit"]),
    },
    {
        "name": "get_customer_profile",
        "description": "Minimal profile of one customer: lifecycle, order metrics, recent orders and "
                       "communications, open follow-ups and the allowed tag names.",
        "input_schema": _obj({"customer_id": _INT}, ["customer_id"]),
    },
    {
        "name": "get_order_history",
        "description": "Most recent orders of a customer. limit must be 1-20.",
        "input_schema": _obj({"customer_id": _INT, "limit": _INT}, ["customer_id", "limit"]),
    },
    {
        "name": "get_communications",
        "description": "Most recent logged communications with a customer. limit must be 1-20.",
        "input_schema": _obj({"customer_id": _INT, "limit": _INT}, ["customer_id", "limit"]),
    },
    {
        "name": "propose_follow_up",
        "description": "PROPOSE a follow-up task (a human approves it later). title: 3-200 chars; "
                       "due_in_days: 1-30; notes: max 500 chars (may be empty); rationale: why, citing the data.",
        "input_schema": _obj({"customer_id": _INT, "title": _STR, "due_in_days": _INT, "notes": _STR,
                              "rationale": _STR}, ["customer_id", "title", "due_in_days", "notes", "rationale"]),
    },
    {
        "name": "propose_tag",
        "description": "PROPOSE adding an existing tag to a customer (a human approves it later). "
                       "tag must be one of the allowed tag names.",
        "input_schema": _obj({"customer_id": _INT, "tag": _STR, "rationale": _STR},
                             ["customer_id", "tag", "rationale"]),
    },
    {
        "name": "propose_draft_message",
        "description": "PROPOSE a draft message for a human to review. It is NOT sent. channel: email or sms; "
                       "body: max 1000 chars, friendly, under 120 words, no discounts above 10%.",
        "input_schema": _obj({"customer_id": _INT, "channel": {"type": "string", "enum": ["email", "sms"]},
                              "subject": _STR, "body": _STR, "rationale": _STR},
                             ["customer_id", "channel", "subject", "body", "rationale"]),
    },
]
for _tool in TOOL_DEFINITIONS:
    _tool["strict"] = True


class AgentToolbox:
    def __init__(self, db: Session, run_id: int, max_proposals: int,
                 clock: Callable[[], datetime] = utcnow):
        self.db = db
        self.run_id = run_id
        self.max_proposals = max_proposals
        self.clock = clock
        self.calls: list[dict] = []
        self.proposals_created = 0
        self._handlers: dict[str, tuple[type[BaseModel], Callable[[Any], dict]]] = {
            "find_customers": (FindCustomersIn, self._find_customers),
            "get_customer_profile": (CustomerIdIn, self._get_customer_profile),
            "get_order_history": (HistoryIn, self._get_order_history),
            "get_communications": (HistoryIn, self._get_communications),
            "propose_follow_up": (ProposeFollowUpIn, self._propose_follow_up),
            "propose_tag": (ProposeTagIn, self._propose_tag),
            "propose_draft_message": (ProposeDraftIn, self._propose_draft),
        }

    @property
    def definitions(self) -> list[dict]:
        return TOOL_DEFINITIONS

    def execute(self, name: str, raw_input: Any) -> tuple[dict, bool]:
        started = time.perf_counter()
        is_error = False
        try:
            if name not in self._handlers:
                raise ToolError(f"Unknown tool '{name}'.")
            model, handler = self._handlers[name]
            result = handler(model.model_validate(raw_input))
        except ValidationError as exc:
            is_error = True
            result = {"error": "invalid_input",
                      "details": [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()][:5]}
        except ToolError as exc:
            is_error = True
            result = {"error": str(exc)}
        self.calls.append({
            "tool": name,
            "input": redact(raw_input if isinstance(raw_input, dict) else {"raw": str(raw_input)[:200]}),
            "ok": not is_error,
            "result_summary": self._summarise(result),
            "ms": round((time.perf_counter() - started) * 1000, 1),
        })
        return result, is_error

    @staticmethod
    def _summarise(result: dict) -> str:
        if "error" in result:
            return f"error: {result['error']}"
        if "customers" in result:
            return f"{len(result['customers'])} customers"
        if "proposal_id" in result:
            return f"proposal #{result['proposal_id']} created (pending approval)"
        if "customer" in result:
            c = result["customer"]
            return (f"profile of {c.get('first_name')}: {c.get('lifecycle_stage')}, "
                    f"{c.get('paid_order_count')} paid orders, {len(result.get('orders', []))} recent orders, "
                    f"{len(result.get('communications', []))} communications")
        if "orders" in result:
            return f"{len(result['orders'])} orders"
        if "communications" in result:
            return f"{len(result['communications'])} communications"
        return json.dumps(result, default=str)[:160]

    # ---------------------------------------------------------------- helpers
    def _customer(self, customer_id: int) -> Customer:
        customer = self.db.get(Customer, customer_id)
        if customer is None or customer.merged_into_id is not None:
            raise ToolError(f"Customer {customer_id} does not exist.")
        return customer

    def _pending(self, customer_id: int, action: ProposalAction | None = None) -> int:
        stmt = select(func.count(AIProposal.id)).where(AIProposal.customer_id == customer_id,
                                                        AIProposal.status == ProposalStatus.PENDING.value)
        if action is not None:
            stmt = stmt.where(AIProposal.action_type == action.value)
        return self.db.scalar(stmt) or 0

    def _open_follow_ups(self, customer_id: int) -> int:
        return self.db.scalar(select(func.count(FollowUp.id)).where(
            FollowUp.customer_id == customer_id, FollowUp.status == FollowUpStatus.OPEN.value)) or 0

    def _create_proposal(self, customer_id: int, action: ProposalAction, payload: dict, rationale: str) -> dict:
        if self.proposals_created >= self.max_proposals:
            raise ToolError(f"Proposal limit reached ({self.max_proposals}). Stop proposing and summarise.")
        if self._pending(customer_id, action):
            raise ToolError("This customer already has a pending proposal of this type.")
        proposal = AIProposal(ai_run_id=self.run_id, customer_id=customer_id, action_type=action.value,
                              payload=payload, rationale=rationale.strip(), status=ProposalStatus.PENDING.value)
        self.db.add(proposal)
        self.db.commit()  # each valid proposal stands on its own, even if the run fails later
        self.proposals_created += 1
        return {"proposal_id": proposal.id, "status": "pending_human_approval"}

    # ---------------------------------------------------------------- read-only tools
    def _find_customers(self, args: FindCustomersIn) -> dict:
        now = self.clock()
        stmt = select(Customer).where(Customer.merged_into_id.is_(None))
        if args.segment in ("at_risk", "lapsed"):
            stmt = stmt.where(Customer.lifecycle_stage == args.segment).order_by(
                Customer.total_spent_cents.desc())
        elif args.segment == "loyal_no_recent_contact":
            recent = exists().where(Communication.customer_id == Customer.id,
                                    Communication.occurred_at >= now - timedelta(days=30))
            stmt = stmt.where(Customer.lifecycle_stage == LifecycleStage.LOYAL.value, ~recent).order_by(
                Customer.total_spent_cents.desc())
        else:
            overdue = exists().where(FollowUp.customer_id == Customer.id,
                                     FollowUp.status == FollowUpStatus.OPEN.value, FollowUp.due_at < now)
            stmt = stmt.where(overdue).order_by(Customer.last_order_at.desc())
        rows = self.db.scalars(stmt.limit(args.limit)).all()
        return {"segment": args.segment, "customers": [
            {"customer_id": c.id, "first_name": c.first_name, "lifecycle_stage": c.lifecycle_stage,
             "paid_order_count": c.order_count, "total_spent": from_cents(c.total_spent_cents),
             "days_since_last_order": None if c.last_order_at is None else (now - c.last_order_at).days,
             "open_follow_ups": self._open_follow_ups(c.id), "pending_proposals": self._pending(c.id)}
            for c in rows]}

    def _get_customer_profile(self, args: CustomerIdIn) -> dict:
        return build_customer_context(self.db, self._customer(args.customer_id), self.clock(),
                                      order_limit=5, comm_limit=5)

    def _get_order_history(self, args: HistoryIn) -> dict:
        self._customer(args.customer_id)
        return {"orders": order_history(self.db, args.customer_id, args.limit)}

    def _get_communications(self, args: HistoryIn) -> dict:
        self._customer(args.customer_id)
        return {"communications": communication_history(self.db, args.customer_id, args.limit)}

    # ---------------------------------------------------------------- proposal tools
    def _propose_follow_up(self, args: ProposeFollowUpIn) -> dict:
        self._customer(args.customer_id)
        if self._open_follow_ups(args.customer_id):
            raise ToolError("Customer already has an open follow-up; do not add another.")
        return self._create_proposal(args.customer_id, ProposalAction.CREATE_FOLLOW_UP,
                                     {"title": args.title.strip(), "due_in_days": args.due_in_days,
                                      "notes": args.notes.strip()}, args.rationale)

    def _propose_tag(self, args: ProposeTagIn) -> dict:
        customer = self._customer(args.customer_id)
        tag = self.db.scalar(select(Tag).where(func.lower(Tag.name) == args.tag.strip().lower()))
        if tag is None:
            raise ToolError(f"Tag '{args.tag}' does not exist. Use one of the allowed tag names.")
        if tag in customer.tags:
            raise ToolError(f"Customer already has the tag '{tag.name}'.")
        return self._create_proposal(args.customer_id, ProposalAction.ADD_TAG,
                                     {"tag_id": tag.id, "tag": tag.name}, args.rationale)

    def _propose_draft(self, args: ProposeDraftIn) -> dict:
        self._customer(args.customer_id)
        return self._create_proposal(args.customer_id, ProposalAction.DRAFT_MESSAGE,
                                     {"channel": args.channel, "subject": args.subject.strip(),
                                      "body": args.body.strip()}, args.rationale)
