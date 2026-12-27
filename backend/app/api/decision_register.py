"""Private human decision register. No automatic decisions or external actions."""
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, UUID4

from app.api.auth import AuthUser, enforce_workspace_ownership, get_current_user, get_current_user_context
from app.api.evidence_requests import Revision, _call
from app.knowledge.db import using_postgres
from app.knowledge.decision_register import DecisionRegister
from app.knowledge.user_storage import UserKnowledgeContext

router = APIRouter(prefix="/api/workspaces/{workspace_id}/decisions", tags=["decisions"])
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=1000)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class DecisionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID4
    ticket_id: UUID4
    expected_request_version: int = Field(ge=1, le=1_000_000, strict=True)
    expected_revision: Revision
    outcome: Literal["PROCEED", "HOLD", "STOP"]
    rationale: Text
    next_action: Text
    responsible_label: Label
    review_date: date
    confirmed: Literal[True]


def _repo(workspace_id, user, ctx):
    enforce_workspace_ownership(user, workspace_id, ctx.repo)
    return DecisionRegister(ctx.db_path)


@router.get("")
def list_records(workspace_id: str, user: AuthUser = Depends(get_current_user),
                 ctx: UserKnowledgeContext = Depends(get_current_user_context)):
    repo = _repo(workspace_id, user, ctx)
    return {"records": _call(repo.list_decisions, workspace_id, user.user_id),
            "durable": using_postgres(), "limit": 50}


@router.get("/review/{ticket_id}")
def review(workspace_id: str, ticket_id: UUID4, user: AuthUser = Depends(get_current_user),
           ctx: UserKnowledgeContext = Depends(get_current_user_context)):
    return _call(_repo(workspace_id, user, ctx).review, workspace_id, user.user_id, str(ticket_id))


@router.get("/{record_id}")
def inspect(workspace_id: str, record_id: UUID4, user: AuthUser = Depends(get_current_user),
            ctx: UserKnowledgeContext = Depends(get_current_user_context)):
    return _call(_repo(workspace_id, user, ctx).inspect_decision, workspace_id, user.user_id, str(record_id))


@router.post("")
def create(workspace_id: str, decision: DecisionCreate, user: AuthUser = Depends(get_current_user),
           ctx: UserKnowledgeContext = Depends(get_current_user_context)):
    return _call(_repo(workspace_id, user, ctx).create_decision, workspace_id,
                 user.user_id, str(decision.id), str(decision.ticket_id),
                 decision.expected_request_version, decision.expected_revision, decision.outcome,
                 decision.rationale, decision.next_action, decision.responsible_label,
                 decision.review_date.isoformat())
