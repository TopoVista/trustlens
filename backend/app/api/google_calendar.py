"""Owner-only Google Calendar API. An explicit preview and confirmation are mandatory."""
from threading import Lock
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool
from pydantic import ValidationError
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, UUID4
from app.api.auth import AuthUser, enforce_workspace_ownership, get_current_user, get_current_user_context
from app.knowledge.user_storage import UserKnowledgeContext
from app.knowledge.evidence_requests import RequestConflict, RequestNotFound
from app.knowledge.google_calendar import CalendarSessions, CalendarHandoff, CalendarUnavailable, configured_provider

router=APIRouter(prefix='/api/workspaces/{workspace_id}/google-calendar',tags=['google-calendar'])
_runtime=None
_runtime_lock=Lock()

def runtime():
    global _runtime
    with _runtime_lock:
        if _runtime is None:
            provider=configured_provider()
            if provider is None: raise HTTPException(503,'Google Calendar is not configured. Use calendar export instead.')
            _runtime=CalendarSessions(provider)
        return _runtime

class AuthorizationComplete(BaseModel):
    model_config=ConfigDict(extra='forbid')
    state:str=Field(min_length=20,max_length=128)
    code:str=Field(min_length=1,max_length=4096)

class EventPreview(BaseModel):
    model_config=ConfigDict(extra='forbid')
    ticket_id:UUID4
    expected_version:int=Field(ge=1,le=1_000_000,strict=True)

class EventConfirm(EventPreview):
    review_hash:Annotated[str,StringConstraints(pattern=r'^[a-f0-9]{64}$')]

def _owner(workspace,user,ctx):
    enforce_workspace_ownership(user,workspace,ctx.repo)
    return (user.user_id,workspace)

def _call(fn,*args):
    try:return fn(*args)
    except RequestNotFound:raise HTTPException(404,'Request or source not found.') from None
    except RequestConflict as exc:raise HTTPException(409,str(exc)) from None
    except CalendarUnavailable as exc:raise HTTPException(503,str(exc)) from None

@router.get('')
def status(workspace_id:str,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context)):
    key=_owner(workspace_id,user,ctx)
    try:return {'configured':True,**runtime().status(key)}
    except HTTPException:return {'configured':False,'connected':False}

@router.post('/authorize')
def authorize(workspace_id:str,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context)):
    key=_owner(workspace_id,user,ctx)
    return {'authorization_url':_call(runtime().start,key)}

@router.post('/complete')
async def complete(workspace_id:str,request:Request,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context)):
    key=_owner(workspace_id,user,ctx); r=runtime()
    # Avoid FastAPI validation errors reflecting the submitted OAuth code/state.
    raw=bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>8192:raise HTTPException(413,'Calendar authorization payload exceeds limit.')
        raw.extend(chunk)
    try:body=AuthorizationComplete.model_validate_json(bytes(raw))
    except ValidationError:raise HTTPException(422,'Invalid Calendar authorization payload.') from None
    await run_in_threadpool(_call,r.complete,key,body.state,body.code)
    return r.status(key)

@router.post('/disconnect')
def disconnect(workspace_id:str,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context)):
    key=_owner(workspace_id,user,ctx); r=runtime(); _call(r.disconnect,key); return r.status(key)

@router.post('/preview')
def preview(workspace_id:str,body:EventPreview,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context)):
    key=_owner(workspace_id,user,ctx); r=runtime(); generation=_call(r.generation,key)
    return _call(CalendarHandoff(ctx.db_path).preview,workspace_id,user.user_id,str(body.ticket_id),body.expected_version,generation)

@router.post('/confirm')
def confirm(workspace_id:str,body:EventConfirm,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context)):
    key=_owner(workspace_id,user,ctx); r=runtime(); generation=_call(r.generation,key)
    return _call(CalendarHandoff(ctx.db_path).execute,workspace_id,user.user_id,str(body.ticket_id),body.expected_version,generation,body.review_hash,r)

@router.get('/receipts/{ticket_id}')
def receipt(workspace_id:str,ticket_id:UUID4,user:AuthUser=Depends(get_current_user),ctx:UserKnowledgeContext=Depends(get_current_user_context)):
    _owner(workspace_id,user,ctx)
    return {'receipt':_call(CalendarHandoff(ctx.db_path).receipt,workspace_id,user.user_id,str(ticket_id))}
