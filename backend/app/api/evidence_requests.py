"""Owner-only evidence request API, separate from query and approval actions."""
from datetime import date
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, UUID4
from app.api.auth import AuthUser, enforce_workspace_ownership, get_current_user, get_current_user_context
from app.knowledge.user_storage import UserKnowledgeContext
from app.knowledge.db import using_postgres
from app.knowledge.evidence_requests import EvidenceRequests, RequestConflict, RequestNotFound

router = APIRouter(prefix="/api/workspaces/{workspace_id}/evidence-requests", tags=["evidence-requests"])
Revision = Annotated[str,StringConstraints(pattern=r"^[a-f0-9]{64}$")]
Question = Annotated[str,StringConstraints(strip_whitespace=True,min_length=5,max_length=500)]
Label = Annotated[str,StringConstraints(strip_whitespace=True,max_length=100)]
Summary = Annotated[str,StringConstraints(strip_whitespace=True,max_length=1000)]

class RequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID4
    source_id: str = Field(min_length=1,max_length=100)
    expected_revision: Revision
    question: Question
    owner_label: Label = ""
    due_date: date | None = None

class RequestTransition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation_id: UUID4
    expected_version: int = Field(ge=1,le=1_000_000,strict=True)
    action: Literal["record_reply","close_review"]
    reply_summary: Summary = ""

def _repo(workspace_id,user,ctx):
    enforce_workspace_ownership(user,workspace_id,ctx.repo)
    return EvidenceRequests(ctx.db_path)

def _call(fn,*args):
    try:
        return fn(*args)
    except RequestNotFound:
        raise HTTPException(status_code=404,detail="Evidence request or source not found.") from None
    except RequestConflict as e:
        raise HTTPException(status_code=409,detail=str(e)) from None

@router.get("")
def list_requests(workspace_id:str,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context)):
    repo=_repo(workspace_id,user,ctx)
    return {"requests":_call(repo.list,workspace_id,user.user_id),"storage_backend":"postgres" if using_postgres() else "sqlite","durable":using_postgres(),"limit":50}

@router.get("/sources/{source_id}/revision")
def source_revision(workspace_id:str,source_id:str,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context)):
    repo=_repo(workspace_id,user,ctx)
    return _call(repo.revision,workspace_id,user.user_id,source_id)

@router.post("")
def create_request(workspace_id:str,request:RequestCreate,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context)):
    repo=_repo(workspace_id,user,ctx)
    return _call(repo.create,workspace_id,user.user_id,str(request.id),request.source_id,request.expected_revision,request.question,request.owner_label,request.due_date.isoformat() if request.due_date else "")

@router.get("/{ticket_id}")
def inspect_request(workspace_id:str,ticket_id:UUID4,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context)):
    repo=_repo(workspace_id,user,ctx)
    return _call(repo.inspect,workspace_id,user.user_id,str(ticket_id))

@router.post("/{ticket_id}/transitions")
def transition_request(workspace_id:str,ticket_id:UUID4,request:RequestTransition,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context)):
    repo=_repo(workspace_id,user,ctx)
    return _call(repo.transition,workspace_id,user.user_id,str(ticket_id),str(request.operation_id),request.expected_version,request.action,request.reply_summary)
