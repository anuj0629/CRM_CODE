from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.ai.base import AIProvider
from app.ai.schemas import (
    AgentRunRequest,
    AIRunDetail,
    AIRunOut,
    AIStatusOut,
    InsightBrief,
    InsightOut,
    ProposalOut,
    RejectRequest,
)
from app.core.config import Settings
from app.core.database import get_db
from app.core.deps import get_actor, get_ai_provider, get_current_user, get_settings_dep
from app.models import AIProposal, AIRun
from app.schemas.common import Page
from app.services import ai as service
from app.services.context import Actor

router = APIRouter(tags=["ai"], dependencies=[Depends(get_current_user)])


def _insight_out(run: AIRun) -> InsightOut:
    return InsightOut(run_id=run.id, provider=run.provider, model=run.model, created_at=run.started_at,
                      brief=InsightBrief.model_validate(run.output))


def _proposal_out(p: AIProposal, customer_name: str | None, provider: str | None) -> ProposalOut:
    out = ProposalOut.model_validate(p)
    out.customer_name, out.provider = customer_name, provider
    return out


@router.get("/ai/status", response_model=AIStatusOut)
def status(provider: AIProvider = Depends(get_ai_provider)) -> dict:
    return service.ai_status(provider)


@router.post("/customers/{customer_id}/insights", response_model=InsightOut)
def generate_insight(customer_id: int, db: Session = Depends(get_db), provider: AIProvider = Depends(get_ai_provider),
                     actor: Actor = Depends(get_actor)) -> InsightOut:
    return _insight_out(service.generate_insight(db, provider, customer_id, actor))


@router.get("/customers/{customer_id}/insights/latest", response_model=InsightOut | None)
def latest_insight(customer_id: int, db: Session = Depends(get_db)) -> InsightOut | None:
    run = service.latest_insight(db, customer_id)
    return _insight_out(run) if run else None


@router.post("/ai/follow-up-agent/run", response_model=AIRunDetail)
def run_agent(body: AgentRunRequest, db: Session = Depends(get_db), provider: AIProvider = Depends(get_ai_provider),
              settings: Settings = Depends(get_settings_dep), actor: Actor = Depends(get_actor)) -> AIRunDetail:
    run = service.run_follow_up_agent(db, provider, settings, actor, body.max_customers)
    return _run_detail(db, run)


def _run_detail(db: Session, run: AIRun) -> AIRunDetail:
    proposals = [_proposal_out(p, n, prov) for p, n, prov in service.proposals_for_run(db, run.id)]
    detail = AIRunDetail.model_validate(run)
    detail.proposals = proposals
    detail.proposals_count = len(proposals)
    return detail


@router.get("/ai/runs", response_model=Page[AIRunOut])
def list_runs(db: Session = Depends(get_db), kind: Literal["insight", "follow_up_agent"] | None = None,
              page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)) -> Page[AIRunOut]:
    rows, total = service.list_runs(db, kind, page, page_size)
    items = []
    for run, count in rows:
        out = AIRunOut.model_validate(run)
        out.proposals_count = count
        items.append(out)
    return Page(items=items, page=page, page_size=page_size, total=total)


@router.get("/ai/runs/{run_id}", response_model=AIRunDetail)
def get_run(run_id: int, db: Session = Depends(get_db)) -> AIRunDetail:
    return _run_detail(db, service.get_run(db, run_id))


@router.get("/ai/proposals", response_model=Page[ProposalOut])
def list_proposals(db: Session = Depends(get_db),
                   status: Literal["pending", "executed", "rejected", "failed", "all"] = "pending",
                   page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100)) -> Page[ProposalOut]:
    rows, total = service.list_proposals(db, None if status == "all" else status, page, page_size)
    return Page(items=[_proposal_out(p, n, prov) for p, n, prov in rows], page=page, page_size=page_size,
                total=total)


@router.post("/ai/proposals/{proposal_id}/approve", response_model=ProposalOut)
def approve(proposal_id: int, db: Session = Depends(get_db), actor: Actor = Depends(get_actor)) -> ProposalOut:
    return _proposal_out(service.approve_proposal(db, proposal_id, actor), None, None)


@router.post("/ai/proposals/{proposal_id}/reject", response_model=ProposalOut)
def reject(proposal_id: int, body: RejectRequest, db: Session = Depends(get_db),
           actor: Actor = Depends(get_actor)) -> ProposalOut:
    return _proposal_out(service.reject_proposal(db, proposal_id, actor, body.reason), None, None)
