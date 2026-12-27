"""Authenticated Workspace MCP review integration; live transport disabled."""
from typing import Literal, Annotated
import re
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, UUID4, ValidationError, StringConstraints
from app.api.auth import AuthUser,get_current_user,get_current_user_context,enforce_workspace_ownership
from app.knowledge.user_storage import UserKnowledgeContext
from app.knowledge.evidence_requests import RequestConflict,RequestNotFound
from app.knowledge.workspace_mcp_review import Unavailable
from app.knowledge.workspace_mcp_integration import MCPReviewJournal

router=APIRouter(prefix="/api/workspaces/{workspace_id}/workspace-mcp/{service}",tags=["workspace-mcp"])
Service=Literal["gmail","calendar"]
Digest=Annotated[str,StringConstraints(pattern=r"^[a-f0-9]{64}$")]

def runtime():
    # Hard-disabled: synthetic runtime must be injected by tests; no env switch.
    return None

def _key(workspace,user,ctx):
    enforce_workspace_ownership(user,workspace,ctx.repo)
    sid=user.claims.get("sid")
    if (not user.is_authenticated or user.auth_method!="jwt" or not isinstance(sid,str)
        or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",sid)):
        raise HTTPException(401,"Verified app session required.")
    return (user.user_id,workspace,sid)

def _available(r):
    if r is None:raise HTTPException(503,"Workspace MCP connection is not enabled.")

def _call(fn,*args):
    try:return fn(*args)
    except RequestNotFound:raise HTTPException(404,"Request or source not found.") from None
    except (Unavailable,RequestConflict):raise HTTPException(409,"Action unavailable; refresh or inspect receipt.") from None

class OptIn(BaseModel):
    model_config=ConfigDict(extra="forbid")
    opt_in:Literal[True]

class Complete(BaseModel):
    model_config=ConfigDict(extra="forbid")
    state:Annotated[str,StringConstraints(pattern=r"^[A-Za-z0-9_-]{20,128}$")]
    code:str=Field(min_length=1,max_length=4096)

class Link(BaseModel):
    model_config=ConfigDict(extra="forbid")
    review_id:Annotated[str,StringConstraints(pattern=r"^[a-f0-9]{32}$")]
    confirmed:Literal[True]

class Preview(BaseModel):
    model_config=ConfigDict(extra="forbid")
    ticket_id:UUID4
    version:int=Field(ge=1,le=1_000_000,strict=True)
    start:str|None=Field(None,max_length=32)
    end:str|None=Field(None,max_length=32)
    zone:str|None=Field(None,max_length=80)
    opt_in:Literal[True]

class Confirm(BaseModel):
    model_config=ConfigDict(extra="forbid")
    ticket_id:UUID4
    version:int=Field(ge=1,le=1_000_000,strict=True)
    review_digest:Digest
    confirmed:Literal[True]

class Respond(BaseModel):
    model_config=ConfigDict(extra="forbid")
    ticket_id:UUID4
    version:int=Field(ge=1,le=1_000_000,strict=True)
    form_digest:Digest
    choice:Literal["ALLOW_ONCE","DENY_ONCE","cancel"]

@router.get("")
def status(workspace_id:str,service:Service,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context),r=Depends(runtime)):
    key=_key(workspace_id,user,ctx)
    if r is None:return {"live_connected":False,"configured":False,"mode":"disabled"}
    return _call(r.oauth.status,key,service)

@router.post("/authorize")
def authorize(workspace_id:str,service:Service,body:OptIn,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context),r=Depends(runtime)):
    key=_key(workspace_id,user,ctx);_available(r)
    return {"authorization_url":_call(r.oauth.start,key,service),"synthetic":True}

@router.post("/complete")
async def complete(workspace_id:str,service:Service,request:Request,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context),r=Depends(runtime)):
    key=_key(workspace_id,user,ctx);_available(r)
    raw=bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>8192:raise HTTPException(413,"Authorization payload exceeds limit.")
        raw.extend(chunk)
    try:body=Complete.model_validate_json(bytes(raw))
    except ValidationError:raise HTTPException(422,"Invalid authorization payload.") from None
    from starlette.concurrency import run_in_threadpool
    return await run_in_threadpool(_call,r.oauth.complete,key,service,body.state,body.code)

@router.post("/link")
def link(workspace_id:str,service:Service,body:Link,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context),r=Depends(runtime)):
    key=_key(workspace_id,user,ctx);_available(r)
    return _call(r.oauth.confirm,key,service,body.review_id)

@router.post("/preview")
def preview(workspace_id:str,service:Service,body:Preview,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context),r=Depends(runtime)):
    key=_key(workspace_id,user,ctx);_available(r)
    return _call(r.preview,key,service,MCPReviewJournal(ctx.db_path),str(body.ticket_id),body.version,body.start,body.end,body.zone)

@router.post("/confirm")
def confirm(workspace_id:str,service:Service,body:Confirm,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context),r=Depends(runtime)):
    key=_key(workspace_id,user,ctx);_available(r)
    return _call(r.confirm,key,service,MCPReviewJournal(ctx.db_path),str(body.ticket_id),body.version,body.review_digest)

@router.post("/respond")
def respond(workspace_id:str,service:Service,body:Respond,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context),r=Depends(runtime)):
    key=_key(workspace_id,user,ctx);_available(r)
    return _call(r.respond,key,service,MCPReviewJournal(ctx.db_path),str(body.ticket_id),body.version,body.form_digest,body.choice)

@router.post("/disconnect")
def disconnect(workspace_id:str,service:Service,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context),r=Depends(runtime)):
    key=_key(workspace_id,user,ctx);_available(r)
    return _call(r.disconnect,key,service,MCPReviewJournal(ctx.db_path))

@router.get("/receipts/{ticket_id}")
def receipt(workspace_id:str,service:Service,ticket_id:UUID4,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context)):
    key=_key(workspace_id,user,ctx)
    return {"receipt":_call(MCPReviewJournal(ctx.db_path).receipt,workspace_id,key[0],str(ticket_id),service)}
