"""AI use cases: insight briefs, follow-up agent runs and the human approval of proposals."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.base import AIProvider, AIProviderError
from app.ai.context import build_customer_context
from app.ai.factory import provider_label
from app.ai.schemas import InsightBrief
from app.ai.tools import AgentToolbox
from app.core.config import Settings
from app.core.database import utcnow
from app.core.errors import AppError, ConflictError, NotFoundError, UpstreamError
from app.models import AIProposal, AIRun, Customer, Tag
from app.models.enums import ProposalAction, ProposalStatus
from app.schemas.engagement import CommunicationCreate, FollowUpCreate
from app.services import communications as comm_service
from app.services import customers as customer_service
from app.services import follow_ups as follow_up_service
from app.services.activity import add_activity
from app.services.audit import record_audit
from app.services.context import Actor
from app.services.customers import get_customer

AGENT_STALE_AFTER = timedelta(minutes=10)


def ai_status(provider: AIProvider) -> dict:
    return {"provider": provider.name, "model": provider.model, "live": provider.name == "claude",
            "label": provider_label(provider)}


def _sanitise_brief(brief: InsightBrief, allowed_tags: list[str], existing: list[str]) -> InsightBrief:
    allowed = {t.lower(): t for t in allowed_tags}
    have = {t.lower() for t in existing}
    tags = []
    for t in brief.suggested_tags:
        key = t.strip().lower()
        if key in allowed and key not in have and allowed[key] not in tags:
            tags.append(allowed[key])
    return brief.model_copy(update={
        "signals": [s.strip() for s in brief.signals if s.strip()][:5],
        "next_best_actions": brief.next_best_actions[:3],
        "suggested_tags": tags[:4],
    })


def generate_insight(db: Session, provider: AIProvider, customer_id: int, actor: Actor) -> AIRun:
    customer = get_customer(db, customer_id)
    context = build_customer_context(db, customer)
    run = AIRun(kind="insight", provider=provider.name, model=provider.model, status="running",
                customer_id=customer.id, created_by_id=actor.user_id)
    db.add(run)
    db.commit()
    try:
        result = provider.generate_insight(context)
    except AIProviderError as exc:
        run.status, run.error, run.finished_at = "failed", str(exc), utcnow()
        db.commit()
        raise UpstreamError(str(exc), code="ai_unavailable") from exc
    brief = _sanitise_brief(result.value, context["allowed_tags"], context["customer"]["existing_tags"])
    run.output = brief.model_dump()
    run.model = result.model or provider.model
    run.input_tokens, run.output_tokens = result.input_tokens, result.output_tokens
    run.status, run.finished_at = "succeeded", utcnow()
    record_audit(db, actor, "ai.insight_generated", "customer", customer.id,
                 after={"run_id": run.id, "provider": provider.name, "risk_level": brief.risk_level})
    db.commit()
    return run


def latest_insight(db: Session, customer_id: int) -> AIRun | None:
    return db.scalar(select(AIRun).where(AIRun.kind == "insight", AIRun.customer_id == customer_id,
                                         AIRun.status == "succeeded").order_by(AIRun.started_at.desc()).limit(1))


def run_follow_up_agent(db: Session, provider: AIProvider, settings: Settings, actor: Actor,
                        max_customers: int) -> AIRun:
    running = db.scalar(select(AIRun).where(AIRun.kind == "follow_up_agent", AIRun.status == "running")
                        .order_by(AIRun.started_at.desc()).limit(1))
    if running is not None:
        if utcnow() - running.started_at < AGENT_STALE_AFTER:
            raise ConflictError("A follow-up sweep is already running.", code="agent_in_progress")
        running.status, running.error = "failed", "Marked failed: run did not finish (stale)."
    run = AIRun(kind="follow_up_agent", provider=provider.name, model=provider.model, status="running",
                created_by_id=actor.user_id)
    db.add(run)
    db.commit()
    toolbox = AgentToolbox(db, run.id, settings.agent_max_proposals)
    try:
        outcome = provider.run_follow_up_agent(toolbox, max_customers)
        run.status, run.summary = "succeeded", outcome.summary
        run.model = outcome.model or provider.model
        run.input_tokens, run.output_tokens = outcome.input_tokens, outcome.output_tokens
    except AIProviderError as exc:
        db.rollback()
        run = db.get(AIRun, run.id)  # type: ignore[assignment]
        run.status, run.error = "failed", str(exc)
    run.tool_calls = toolbox.calls
    run.finished_at = utcnow()
    record_audit(db, actor, "ai.agent_run", "ai_run", run.id,
                 after={"provider": provider.name, "status": run.status, "proposals": toolbox.proposals_created,
                        "tool_calls": len(toolbox.calls)})
    db.commit()
    return run


def get_run(db: Session, run_id: int) -> AIRun:
    run = db.get(AIRun, run_id)
    if run is None:
        raise NotFoundError("AI run not found.")
    return run


def proposals_for_run(db: Session, run_id: int) -> list[tuple[AIProposal, str, str]]:
    return _proposal_rows(db, select(AIProposal).where(AIProposal.ai_run_id == run_id))[0]


def list_runs(db: Session, kind: str | None, page: int, page_size: int) -> tuple[list[tuple[AIRun, int]], int]:
    stmt = select(AIRun)
    if kind:
        stmt = stmt.where(AIRun.kind == kind)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    runs = db.scalars(stmt.order_by(AIRun.started_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    rows = db.execute(
        select(AIProposal.ai_run_id, func.count(AIProposal.id))
        .where(AIProposal.ai_run_id.in_([r.id for r in runs])).group_by(AIProposal.ai_run_id)
    ).all()
    counts = {run_id: count for run_id, count in rows}  # noqa: C416 - Row objects unpack like tuples
    return [(r, int(counts.get(r.id, 0))) for r in runs], total


def _proposal_rows(db: Session, stmt, page: int = 1, page_size: int = 100):
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    name = (Customer.first_name + " " + Customer.last_name).label("customer_name")
    sub = stmt.subquery()
    rows = db.execute(
        select(AIProposal, name, AIRun.provider)
        .join(sub, sub.c.id == AIProposal.id)
        .join(Customer, Customer.id == AIProposal.customer_id)
        .join(AIRun, AIRun.id == AIProposal.ai_run_id)
        .order_by(AIProposal.created_at.desc(), AIProposal.id.desc())
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    return [(p, (n or "").strip(), prov) for p, n, prov in rows], total


def list_proposals(db: Session, status: str | None, page: int, page_size: int):
    stmt = select(AIProposal)
    if status:
        stmt = stmt.where(AIProposal.status == status)
    return _proposal_rows(db, stmt, page, page_size)


def _get_pending(db: Session, proposal_id: int) -> AIProposal:
    proposal = db.get(AIProposal, proposal_id)
    if proposal is None:
        raise NotFoundError("Proposal not found.")
    if proposal.status != ProposalStatus.PENDING.value:
        raise ConflictError(f"Proposal is already {proposal.status}.", code="proposal_not_pending")
    return proposal


def approve_proposal(db: Session, proposal_id: int, actor: Actor) -> AIProposal:
    """Human approval: only now is the proposed action executed, through the normal services."""
    proposal = _get_pending(db, proposal_id)
    payload = proposal.payload
    try:
        if proposal.action_type == ProposalAction.CREATE_FOLLOW_UP.value:
            fu = follow_up_service.create_follow_up(
                db, FollowUpCreate(customer_id=proposal.customer_id, title=payload["title"],
                                   notes=payload.get("notes") or None,
                                   due_at=utcnow() + timedelta(days=int(payload["due_in_days"]))),
                actor, source="ai", commit=False)
            result = {"follow_up_id": fu.id}
        elif proposal.action_type == ProposalAction.ADD_TAG.value:
            tag = db.get(Tag, int(payload["tag_id"]))
            if tag is None:
                raise AppError("The proposed tag no longer exists.", code="tag_missing")
            customer_service.add_tag(db, proposal.customer_id, tag.id, actor, commit=False)
            result = {"tag": tag.name}
        elif proposal.action_type == ProposalAction.DRAFT_MESSAGE.value:
            comm = comm_service.create_communication(
                db, CommunicationCreate(customer_id=proposal.customer_id, channel=payload["channel"],
                                        direction="outbound", subject=payload.get("subject") or None,
                                        body=payload["body"], status="draft"), actor, commit=False)
            result = {"communication_id": comm.id, "status": "draft"}
        else:  # pragma: no cover - guarded by a DB check constraint
            raise AppError("Unknown proposal type.")
    except (AppError, KeyError, ValueError) as exc:
        db.rollback()
        proposal = db.get(AIProposal, proposal_id)  # type: ignore[assignment]
        proposal.status = ProposalStatus.FAILED.value
        proposal.result = {"error": getattr(exc, "message", str(exc))}
        proposal.decided_by_id, proposal.decided_at = actor.user_id, utcnow()
        record_audit(db, actor, "ai.proposal_failed", "ai_proposal", proposal.id, after=proposal.result)
        db.commit()
        raise AppError(f"Could not apply the proposal: {proposal.result['error']}", code="proposal_failed") from exc

    proposal.status = ProposalStatus.EXECUTED.value
    proposal.result = result
    proposal.decided_by_id, proposal.decided_at = actor.user_id, utcnow()
    add_activity(db, proposal.customer_id, "ai_suggestion_applied",
                 f"Approved AI suggestion: {proposal.action_type.replace('_', ' ')}", actor,
                 details={"proposal_id": proposal.id})
    record_audit(db, actor, "ai.proposal_approved", "ai_proposal", proposal.id,
                 after={"action_type": proposal.action_type, "result": result})
    db.commit()
    return proposal


def reject_proposal(db: Session, proposal_id: int, actor: Actor, reason: str | None) -> AIProposal:
    proposal = _get_pending(db, proposal_id)
    proposal.status = ProposalStatus.REJECTED.value
    proposal.result = {"reason": reason} if reason else None
    proposal.decided_by_id, proposal.decided_at = actor.user_id, utcnow()
    record_audit(db, actor, "ai.proposal_rejected", "ai_proposal", proposal.id, after={"reason": reason})
    db.commit()
    return proposal
