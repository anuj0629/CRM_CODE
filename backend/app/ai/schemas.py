from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import ORMModel

# ---------------------------------------------------------------- structured model output
ActionKind = Literal["call", "email", "offer_discount", "check_in", "resolve_issue", "upsell", "thank_you"]


class NextAction(BaseModel):
    action: ActionKind
    priority: Literal["high", "medium", "low"]
    description: str = Field(description="One concrete sentence specific to this customer.")


class InsightBrief(BaseModel):
    """Schema Claude must return (enforced via structured outputs, then validated again server-side)."""

    summary: str = Field(description="Two or three sentences summarising the relationship, based only on the data.")
    risk_level: Literal["low", "medium", "high"] = Field(description="Risk of losing this customer.")
    risk_reason: str = Field(description="One sentence explaining the risk level.")
    signals: list[str] = Field(description="Up to 5 short factual observations taken from the data.")
    next_best_actions: list[NextAction] = Field(description="1 to 3 recommended actions, highest priority first.")
    suggested_tags: list[str] = Field(description="Only names from allowed_tags. May be empty.")


# ---------------------------------------------------------------- agent tool inputs (server-side validation)
Segment = Literal["at_risk", "lapsed", "loyal_no_recent_contact", "overdue_follow_ups"]


class _ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FindCustomersIn(_ToolInput):
    segment: Segment
    limit: int = Field(ge=1, le=20)


class CustomerIdIn(_ToolInput):
    customer_id: int = Field(ge=1)


class HistoryIn(_ToolInput):
    customer_id: int = Field(ge=1)
    limit: int = Field(ge=1, le=20)


class ProposeFollowUpIn(_ToolInput):
    customer_id: int = Field(ge=1)
    title: str = Field(min_length=3, max_length=200)
    due_in_days: int = Field(ge=1, le=30)
    notes: str = Field(default="", max_length=500)
    rationale: str = Field(min_length=5, max_length=600)


class ProposeTagIn(_ToolInput):
    customer_id: int = Field(ge=1)
    tag: str = Field(min_length=1, max_length=50)
    rationale: str = Field(min_length=5, max_length=600)


class ProposeDraftIn(_ToolInput):
    customer_id: int = Field(ge=1)
    channel: Literal["email", "sms"]
    subject: str = Field(default="", max_length=200)
    body: str = Field(min_length=1, max_length=1000)
    rationale: str = Field(min_length=5, max_length=600)


# ---------------------------------------------------------------- API models
class AIStatusOut(BaseModel):
    provider: str
    model: str | None
    live: bool
    label: str


class InsightOut(BaseModel):
    run_id: int
    provider: str
    model: str | None
    created_at: datetime
    brief: InsightBrief


class AgentRunRequest(BaseModel):
    max_customers: int = Field(default=5, ge=1, le=10)


class RejectRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=300)


class ProposalOut(ORMModel):
    id: int
    ai_run_id: int
    customer_id: int
    customer_name: str | None = None
    action_type: str
    payload: dict
    rationale: str
    status: str
    provider: str | None = None
    decided_by_id: int | None
    decided_at: datetime | None
    result: dict | None
    created_at: datetime


class AIRunOut(ORMModel):
    id: int
    kind: str
    provider: str
    model: str | None
    status: str
    customer_id: int | None
    summary: str | None
    error: str | None
    input_tokens: int
    output_tokens: int
    started_at: datetime
    finished_at: datetime | None
    proposals_count: int = 0


class AIRunDetail(AIRunOut):
    tool_calls: list
    proposals: list[ProposalOut] = []
