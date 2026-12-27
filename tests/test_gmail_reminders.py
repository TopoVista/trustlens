"""Local authenticated-route fixtures, no network or real account grants."""
from concurrent.futures import ThreadPoolExecutor
import base64
import hashlib
from email.parser import BytesParser
from email import policy
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.main import app
from app.api.auth import AuthUser, get_current_user
from app.api.gmail_reminders import get_synthetic_session
from app.knowledge import user_storage
from app.knowledge.db import get_db_connection
from app.knowledge.gmail_reminders import verify_fixture_identity, SyntheticGmailSession, GmailUnavailable, SEND_SCOPE


def identity(owner,workspace,now,**changes):
    key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    token="fixture-access"
    nonce="fixture-nonce-"+"x"*32
    claims={"iss":"https://accounts.google.com","aud":"fixture-client","sub":"fixture-sub",
            "email":"fixture@example.invalid","email_verified":True,"nonce":nonce,
            "iat":int(now),"exp":int(now)+600,
            "at_hash":base64.urlsafe_b64encode(hashlib.sha256(token.encode()).digest()[:16]).rstrip(b"=").decode()}
    claims["email"]="synthetic.trustlens@gmail.com"
    claims.update(changes)
    return verify_fixture_identity(token=jwt.encode(claims,key,algorithm="RS256"),access_token=token,
        scopes={"openid","email",SEND_SCOPE},public_key=key.public_key(),audience="fixture-client",
        expected_nonce=nonce,owner=owner,workspace=workspace,expected_google_subject="fixture-sub",
        expected_verified_email="synthetic.trustlens@gmail.com",now=now)


@pytest.fixture
def setup(tmp_path,monkeypatch):
    monkeypatch.delenv("DATABASE_URL",raising=False)
    monkeypatch.setattr(user_storage,"USERS_ROOT_DIR",tmp_path/"users")
    user_storage._USER_CONTEXT_CACHE.clear()
    owner="gmail_fixture_alice"
    email="synthetic.trustlens@gmail.com"
    from fastapi import Request
    def user(request:Request):
        subject=request.headers.get("x-test-owner",owner)
        return AuthUser(subject,email=email,is_authenticated=True,auth_method="jwt")
    app.dependency_overrides[get_current_user]=user
    calls=[]; now=[1000]; fail=[False]
    try:
        with TestClient(app,base_url="http://localhost",client=("127.0.0.1",50000)) as c:
            ws=c.get("/api/workspaces").json()[0]["id"]
            ctx=user_storage.get_user_context(owner)
            source=ctx.repo.add_document(ws,"Private source","fixture.txt","txt","Secret synthetic source")
            root=f"/api/workspaces/{ws}"; req=root+"/evidence-requests"; url=root+"/gmail-reminders"
            revision=c.get(f"{req}/sources/{source}/revision").json()["revision"]
            ticket=str(uuid4())
            assert c.post(req,json={"id":ticket,"source_id":source,"expected_revision":revision,
                "question":"Private follow-up question","owner_label":"Private person","due_date":"2027-02-01"}).status_code==200
            def transport(payload):
                calls.append(payload)
                if fail[0]:raise TimeoutError()
                return {"id":"synthetic-message"}
            verified=identity(owner,ws,now[0])
            session=SyntheticGmailSession(verified,transport,now=lambda:now[0])
            app.dependency_overrides[get_synthetic_session]=lambda:session
            yield c,url,{"ticket_id":ticket,"expected_version":1},calls,now,fail,ctx,source
    finally:
        app.dependency_overrides.pop(get_current_user,None)
        app.dependency_overrides.pop(get_synthetic_session,None)
        user_storage._USER_CONTEXT_CACHE.clear()


def test_owner_exact_review_no_private_text_and_durable_receipt(setup):
    c,url,base,calls,*_=setup
    assert c.get(url).json()=={"configured":False,"connected":False,"mode":"review_only"}
    assert c.post(url+"/preview",json={**base,"opt_in":False}).status_code==422
    assert c.post(url+"/preview",json={**base,"opt_in":True},headers={"x-test-owner":"other"}).status_code==404
    preview=c.post(url+"/preview",json={**base,"opt_in":True}).json()
    assert "Private" not in str(preview) and "Secret" not in str(preview) and not calls
    confirm={**base,"confirmed":True,"review_id":preview["review_id"],"review_hash":preview["review_hash"]}
    assert c.post(url+"/confirm",json={**confirm,"review_hash":"0"*64}).status_code==409
    assert c.post(url+"/confirm",json=confirm,headers={"x-test-owner":"other"}).status_code==404
    with ThreadPoolExecutor(max_workers=2) as pool:
        result=list(pool.map(lambda _:c.post(url+"/confirm",json=confirm).json(),range(2)))
    assert sorted(x["replayed"] for x in result)==[False,True] and len(calls)==1
    parsed=BytesParser(policy=policy.default).parsebytes(base64.urlsafe_b64decode(calls[0]["raw"]))
    assert parsed["To"]==preview["message"]["recipient"]
    assert parsed["Subject"]==preview["message"]["subject"] and parsed.get_content().strip()==preview["message"]["body"]
    assert "Private" not in parsed.get_content() and "Bcc" not in parsed and "Cc" not in parsed
    assert c.get(url+"/receipts/"+base["ticket_id"]).json()["receipt"]["status"]=="SYNTHETIC_ACCEPTED"
    assert c.get(url+"/receipts/"+base["ticket_id"],headers={"x-test-owner":"other"}).status_code==404


def test_ambiguous_and_no_second_review_send(setup):
    c,url,base,calls,now,fail,*_=setup
    preview=c.post(url+"/preview",json={**base,"opt_in":True}).json()
    data={**base,"confirmed":True,"review_id":preview["review_id"],"review_hash":preview["review_hash"]}
    fail[0]=True
    assert c.post(url+"/confirm",json=data).json()["status"]=="PENDING_UNKNOWN"
    assert c.post(url+"/confirm",json=data).json()["replayed"] is True
    fresh=c.post(url+"/preview",json={**base,"opt_in":True}).json()
    assert c.post(url+"/confirm",json={**data,"review_id":fresh["review_id"],"review_hash":fresh["review_hash"]}).status_code==409
    assert len(calls)==1


def test_expired_stale_and_disabled(setup):
    c,url,base,calls,now,fail,ctx,source=setup
    preview=c.post(url+"/preview",json={**base,"opt_in":True}).json()
    data={**base,"confirmed":True,"review_id":preview["review_id"],"review_hash":preview["review_hash"]}
    now[0]+=301
    assert c.post(url+"/confirm",json=data).status_code==409
    fresh=c.post(url+"/preview",json={**base,"opt_in":True}).json()
    data={**data,"review_id":fresh["review_id"],"review_hash":fresh["review_hash"]}
    conn=get_db_connection(ctx.db_path)
    with conn:conn.execute("UPDATE documents SET raw_content=? WHERE id=?",("New synthetic content",source))
    conn.close()
    assert c.post(url+"/confirm",json=data).status_code==409
    app.dependency_overrides.pop(get_synthetic_session,None)
    assert c.post(url+"/preview",json={**base,"opt_in":True}).status_code==503
    assert not calls


def test_identity_wrong_verified_claims():
    for changes in ({"sub":"different"},{"nonce":"wrong"},{"email_verified":False},{"email":"other@gmail.com"},
                    {"exp":1000},{"iss":"https://not-google.invalid"},{"aud":"other-client"}):
        with pytest.raises(GmailUnavailable):
            identity("owner","workspace",1000,**changes)


def test_dev_header_cannot_enable_reminders(setup):
    c,url,base,calls,*_=setup
    app.dependency_overrides.pop(get_current_user,None)
    assert c.post(url+"/preview",json={**base,"opt_in":True},headers={"x-user-id":"gmail_fixture_alice"}).status_code==401
    assert not calls
