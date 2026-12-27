"""All provider traffic is synthetic; no Google credentials or real requests."""
import base64
import hashlib
import json
from urllib.parse import parse_qs,urlsplit

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from app.knowledge.gmail_reminders import GmailUnavailable,SEND_SCOPE
from app.knowledge.evidence_requests import RequestConflict
from app.knowledge.gmail_oauth_link import (OAuthConfiguration, GoogleOAuthProvider,
    OAuthLink,TOKEN_URL,JWKS_URL,REVOKE_URL,configured_link)

def b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

def uint(n):
    return b64(n.to_bytes((n.bit_length()+7)//8,"big"))

class Fixture:
    def __init__(self):
        self.now=1000
        self.key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        self.other=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        self.calls=[]
        self.changes={}
        self.kid="fixture"
        self.ttl=60
        self.access="fixture-access-token"
        self.owner=("owner","workspace","browser-session","synthetic.fixture@gmail.com")
        c=OAuthConfiguration("fixture-client","https://example.invalid/gmail-reminders-callback.html","fixture-secret")
        self.provider=GoogleOAuthProvider(c,self.request)
        self.link=OAuthLink(self.provider,now=lambda:self.now,synthetic=True)
    def start(self,key=None):
        self.params=parse_qs(urlsplit(self.link.start(key or self.owner)).query)
        return self.params["state"][0]
    def request(self,method,url,**kwargs):
        self.calls.append((method,url))
        if url==JWKS_URL:
            nums=self.key.public_key().public_numbers()
            return json.dumps({"keys":[{"kid":self.kid,"kty":"RSA","alg":"RS256","use":"sig","n":uint(nums.n),"e":uint(nums.e)}]}).encode(),{"cache-control":f"public, max-age={self.ttl}"}
        if url==REVOKE_URL:return b"",{}
        assert url==TOKEN_URL
        proof=kwargs["data"]["code_verifier"]
        assert b64(hashlib.sha256(proof.encode()).digest())==self.params["code_challenge"][0]
        claims={"iss":"https://accounts.google.com","aud":"fixture-client","sub":"synthetic-sub",
                "email":self.owner[3],"email_verified":True,"nonce":self.params["nonce"][0],
                "iat":self.now,"exp":self.now+600,
                "at_hash":b64(hashlib.sha256(self.access.encode()).digest()[:16])}
        claims.update(self.changes)
        token=jwt.encode(claims,self.key,algorithm="RS256",headers={"kid":self.kid})
        return json.dumps({"access_token":self.access,"id_token":token,"token_type":"Bearer",
                           "expires_in":600,"scope":"openid email "+SEND_SCOPE}).encode(),{}
    def complete(self,state,key=None):
        return self.link.complete(key or self.owner,state,"fixture-code")


def test_explicit_link_review_and_idempotent_disconnect():
    f=Fixture()
    state=f.start()
    assert f.params["scope"]==["openid email "+SEND_SCOPE]
    assert f.params["code_challenge_method"]==["S256"] and f.params["access_type"]==["online"]
    assert "fixture-secret" not in str(f.params)
    result=f.complete(state)
    assert result["linked"] is False and result["synthetic"] is True
    assert not f.link.status(f.owner)["connected"]
    with pytest.raises(RequestConflict):f.complete(state)
    with pytest.raises(RequestConflict):f.link.confirm_link(f.owner,"0"*32)
    link=f.link.confirm_link(f.owner,result["link_review_id"])
    assert link["synthetic_link_confirmed"] and not link["connected"] and not link["send_available"]
    assert f.link.confirm_link(f.owner,result["link_review_id"])==link
    assert f.link.disconnect(f.owner)["synthetic_link_confirmed"] is False
    assert len([c for c in f.calls if c[1]==REVOKE_URL])==1


def test_state_session_owner_expiry_no_network():
    f=Fixture(); state=f.start()
    for key in (("other",*f.owner[1:]),(f.owner[0],"other",*f.owner[2:]),
                (*f.owner[:2],"changed-session",f.owner[3]),(*f.owner[:3],"other@gmail.com")):
        with pytest.raises(RequestConflict):f.complete(state,key)
    f.now+=301
    with pytest.raises(RequestConflict):f.complete(state)
    assert not f.calls


@pytest.mark.parametrize("claims",[
    {"iss":"https://example.invalid"},{"aud":"other-client"},{"sub":""},{"email_verified":False},
    {"email":"other@gmail.com"},{"nonce":"wrong"},{"at_hash":"wrong"},{"exp":1000},
])
def test_invalid_identity_no_link(claims):
    f=Fixture(); f.changes=claims; state=f.start()
    with pytest.raises(GmailUnavailable):f.complete(state)
    assert not f.link.status(f.owner)["link_review_pending"]
    assert ( "POST",REVOKE_URL) in f.calls


def test_keys_cache_unknown_refresh_and_expiry():
    f=Fixture(); old=f.link.cache.key("fixture")
    assert f.link.cache.key("fixture") is old
    f.key=f.other; f.kid="next"
    with pytest.raises(GmailUnavailable):f.link.cache.key("next")
    f.now+=31
    assert f.link.cache.key("next") is not old
    f.now+=61;f.ttl=0
    with pytest.raises(GmailUnavailable):f.link.cache.key("next")


def test_review_expiry_disconnect_and_default_disabled(monkeypatch):
    monkeypatch.delenv("TRUSTLENS_GOOGLE_GMAIL_ENABLED",raising=False)
    assert configured_link() is None
    f=Fixture(); result=f.complete(f.start())
    f.now+=301
    with pytest.raises(RequestConflict):f.link.confirm_link(f.owner,result["link_review_id"])
    f.link.disconnect(f.owner)
    assert not f.link.status(f.owner)["synthetic_link_confirmed"]


def test_unverified_email_app_route(setup_unused=None):
    from fastapi import HTTPException
    from app.api.auth import AuthUser
    from app.api.gmail_reminders import _oauth_key
    user=AuthUser("owner",email="synthetic.fixture@gmail.com",auth_method="jwt",is_authenticated=True,
                  claims={"sid":"session","email_verified":False})
    with pytest.raises(HTTPException):_oauth_key("workspace",user)
    user.claims["email_verified"]=True
    assert _oauth_key("workspace",user)==("owner","workspace","session","synthetic.fixture@gmail.com")


def test_authenticated_route_link_lifecycle(tmp_path,monkeypatch):
    from fastapi import Request
    from fastapi.testclient import TestClient
    from app.main import app
    from app.api.auth import AuthUser,get_current_user
    from app.api.gmail_reminders import get_oauth_link
    from app.knowledge import user_storage
    f=Fixture()
    monkeypatch.delenv("DATABASE_URL",raising=False)
    monkeypatch.setattr(user_storage,"USERS_ROOT_DIR",tmp_path/"users")
    user_storage._USER_CONTEXT_CACHE.clear()
    def user(request:Request):
        return AuthUser(request.headers.get("x-fixture-owner","owner"),email=f.owner[3],
                        is_authenticated=True,auth_method="jwt",
                        claims={"sid":request.headers.get("x-fixture-session","browser-session"),"email_verified":True})
    app.dependency_overrides[get_current_user]=user
    app.dependency_overrides[get_oauth_link]=lambda:f.link
    try:
        with TestClient(app,base_url="http://localhost",client=("127.0.0.1",50000)) as c:
            workspace=c.get("/api/workspaces").json()[0]["id"]
            f.owner=(f.owner[0],workspace,*f.owner[2:])
            url=f"/api/workspaces/{workspace}/gmail-reminders"
            assert c.post(url+"/authorize",json={"opt_in":False}).status_code==422
            assert c.post(url+"/authorize",json={"opt_in":True},headers={"x-fixture-owner":"other"}).status_code==404
            start=c.post(url+"/authorize",json={"opt_in":True})
            assert start.status_code==200
            f.params=parse_qs(urlsplit(start.json()["authorization_url"]).query)
            state=f.params["state"][0]
            bad=c.post(url+"/complete",json={"state":"bad","code":"private-fixture-code"})
            assert bad.status_code==422 and "private-fixture-code" not in bad.text
            data={"state":state,"code":"fixture-code"}
            assert c.post(url+"/complete",json=data,headers={"x-fixture-session":"changed"}).status_code==409
            response=c.post(url+"/complete",json=data)
            assert response.status_code==200
            assert "fixture-access-token" not in response.text
            review=response.json()
            assert review["verified_email"]==f.owner[3] and not review["linked"]
            confirm={"link_review_id":review["link_review_id"],"confirmed":True}
            assert c.post(url+"/link",json=confirm,headers={"x-fixture-owner":"other"}).status_code==404
            assert c.post(url+"/link",json={**confirm,"confirmed":False}).status_code==422
            response=c.post(url+"/link",json=confirm).json()
            assert response["synthetic_link_confirmed"] and not response["connected"]
            assert c.post(url+"/link",json=confirm).json()==response
            assert not c.post(url+"/disconnect").json()["synthetic_link_confirmed"]
    finally:
        app.dependency_overrides.pop(get_current_user,None)
        app.dependency_overrides.pop(get_oauth_link,None)
        user_storage._USER_CONTEXT_CACHE.clear()


def test_policy_guard_cannot_activate_with_environment(monkeypatch):
    # These are fixture strings, never real credentials or endpoints.
    monkeypatch.setenv("TRUSTLENS_GOOGLE_GMAIL_ENABLED","true")
    monkeypatch.setenv("TRUSTLENS_GOOGLE_GMAIL_CLIENT_ID","fixture-client")
    monkeypatch.setenv("TRUSTLENS_GOOGLE_GMAIL_CLIENT_SECRET","fixture-secret")
    monkeypatch.setenv("TRUSTLENS_GOOGLE_GMAIL_REDIRECT_URI","https://example.invalid/gmail-reminders-callback.html")
    assert configured_link() is None
    provider=GoogleOAuthProvider(OAuthConfiguration("fixture","https://example.invalid/gmail-reminders-callback.html","fixture"))
    with pytest.raises(GmailUnavailable):
        provider.exchange("fixture-code","fixture-verifier")
    with pytest.raises(GmailUnavailable):
        provider.keys()
    with pytest.raises(GmailUnavailable):
        provider.revoke("fixture-token")
    with pytest.raises(GmailUnavailable):
        OAuthLink(provider)
