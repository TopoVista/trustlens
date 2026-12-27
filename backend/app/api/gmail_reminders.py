"""Disabled-by-default Gmail preview/confirmation and durable receipt routes."""
from typing import Annotated, Literal
from threading import Lock
import re
from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, UUID4, ValidationError

from app.api.auth import AuthUser, enforce_workspace_ownership, get_current_user,get_current_user_context
from app.knowledge.user_storage import UserKnowledgeContext
from app.knowledge.evidence_requests import RequestNotFound, RequestConflict
from app.knowledge.gmail_reminders import GmailReminders, GmailUnavailable
from app.knowledge.gmail_oauth_link import configured_link

router=APIRouter(prefix="/api/workspaces/{workspace_id}/gmail-reminders",tags=["gmail-reminders"])


_link_runtime=None
_link_lock=Lock()

def get_oauth_link():
    global _link_runtime
    with _link_lock:
        if _link_runtime is None:_link_runtime=configured_link()
        return _link_runtime

def get_synthetic_session():
    # No live OAuth config or production provider activation. A test can
    # override this dependency with an isolated synthetic provider only.
    return None


class LinkStart(BaseModel):
    model_config=ConfigDict(extra="forbid")
    opt_in:Literal[True]

class LinkComplete(BaseModel):
    model_config=ConfigDict(extra="forbid")
    state:Annotated[str,StringConstraints(pattern=r"^[A-Za-z0-9_-]{20,128}$")]
    code:str=Field(min_length=1,max_length=4096)

class LinkConfirm(BaseModel):
    model_config=ConfigDict(extra="forbid")
    link_review_id:Annotated[str,StringConstraints(pattern=r"^[a-f0-9]{32}$")]
    confirmed:Literal[True]

class Preview(BaseModel):
    model_config=ConfigDict(extra="forbid")
    ticket_id:UUID4
    expected_version:int=Field(ge=1,le=1_000_000,strict=True)
    opt_in:Literal[True]


class Confirmation(BaseModel):
    model_config=ConfigDict(extra="forbid")
    ticket_id:UUID4
    expected_version:int=Field(ge=1,le=1_000_000,strict=True)
    review_id:Annotated[str,StringConstraints(pattern=r"^[a-f0-9]{32}$")]
    review_hash:Annotated[str,StringConstraints(pattern=r"^[a-f0-9]{64}$")]
    confirmed:Literal[True]


def _repo(workspace,user,ctx):
    if not user.is_authenticated or user.auth_method != "jwt":
        raise HTTPException(401,"Authenticated owner required.")
    enforce_workspace_ownership(user,workspace,ctx.repo)
    return GmailReminders(ctx.db_path)


def _call(fn,*args):
    try:return fn(*args)
    except RequestNotFound:raise HTTPException(404,"Request or source not found.") from None
    except RequestConflict as exc:raise HTTPException(409,str(exc)) from None
    except GmailUnavailable:raise HTTPException(503,"Verified self-addressed reminder session unavailable.") from None


def _available(session):
    if session is None:
        raise HTTPException(503,"Gmail connection is not enabled.")


def _oauth_key(workspace,user):
    # App-session verified email AND server-issued session ID are mandatory;
    # if the app identity contract lacks them, connection is unavailable.
    sid=user.claims.get("sid")
    if (not isinstance(sid,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",sid)
            or user.claims.get("email_verified") is not True
            or not isinstance(user.email,str)
            or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+%-]{0,63}@gmail\.com",user.email,re.I)):
        raise HTTPException(403,"Verified Gmail identity and session required.")
    return (user.user_id,workspace,sid,user.email)


@router.get("")
def status(workspace_id:str,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context),link=Depends(get_oauth_link)):
    _repo(workspace_id,user,ctx)
    if link is None:return {"configured":False,"connected":False,"mode":"review_only"}
    return _call(link.status,_oauth_key(workspace_id,user))


@router.post("/authorize")
def authorize(workspace_id:str,body:LinkStart,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context),link=Depends(get_oauth_link)):
    _repo(workspace_id,user,ctx)
    _available(link)
    return {"authorization_url":_call(link.start,_oauth_key(workspace_id,user))}


@router.post("/complete")
async def complete(workspace_id:str,request:Request,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context),link=Depends(get_oauth_link)):
    _repo(workspace_id,user,ctx)
    _available(link)
    key=_oauth_key(workspace_id,user)
    # Do not let default validation reflect submitted authorization codes.
    raw=bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>8192:raise HTTPException(413,"Authorization payload exceeds limit.")
        raw.extend(chunk)
    try:body=LinkComplete.model_validate_json(bytes(raw))
    except ValidationError:raise HTTPException(422,"Invalid Gmail authorization payload.") from None
    return await run_in_threadpool(_call,link.complete,key,body.state,body.code)


@router.post("/link")
def confirm_link(workspace_id:str,body:LinkConfirm,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context),link=Depends(get_oauth_link)):
    _repo(workspace_id,user,ctx)
    _available(link)
    return _call(link.confirm_link,_oauth_key(workspace_id,user),body.link_review_id)


@router.post("/disconnect")
def disconnect(workspace_id:str,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context),link=Depends(get_oauth_link)):
    _repo(workspace_id,user,ctx)
    _available(link)
    return _call(link.disconnect,_oauth_key(workspace_id,user))


@router.post("/preview")
def preview(workspace_id:str,body:Preview,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context),session=Depends(get_synthetic_session)):
    repo=_repo(workspace_id,user,ctx)
    _available(session)
    return _call(repo.preview,workspace_id,user.user_id,user.email,str(body.ticket_id),body.expected_version,session)


@router.post("/confirm")
def confirm(workspace_id:str,body:Confirmation,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context),session=Depends(get_synthetic_session)):
    repo=_repo(workspace_id,user,ctx)
    _available(session)
    return _call(repo.confirm,workspace_id,user.user_id,user.email,str(body.ticket_id),body.expected_version,body.review_id,body.review_hash,session)


@router.get("/receipts/{ticket_id}")
def receipt(workspace_id:str,ticket_id:UUID4,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context)):
    return {"receipt":_call(_repo(workspace_id,user,ctx).receipt,workspace_id,user.user_id,str(ticket_id))}
