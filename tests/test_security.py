"""
Security hardening tests for TrustLens.

Verifies:
1. JWT signature verification (production mode) - forged, expired, wrong-signature,
   and 'none'-algorithm tokens are all rejected; valid tokens are accepted.
2. Development-mode authentication (x-user-id) is properly scoped and required.
3. Workspace ownership enforcement prevents IDOR / cross-user access.
"""
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
import jwt as pyjwt
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization

# Ensure backend package is in python path
backend_dir = Path(__file__).resolve().parents[1] / "backend"
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

import app.api.auth as auth_mod
from app.api.auth import AuthUser, WorkspaceOwnershipError, enforce_workspace_ownership
from app.knowledge import user_storage as user_storage_mod
from app.main import app

client = TestClient(app,base_url="http://localhost",client=("127.0.0.1",50000))

SECRET = rsa.generate_private_key(public_exponent=65537,key_size=2048)
OTHER_SECRET = rsa.generate_private_key(public_exponent=65537,key_size=2048)
PUBLIC_KEY = SECRET.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo).decode()
ISSUER = "https://issuer.example.test"
PARTY = "https://app.example.test"
KID = "kid-test-rsa"


def _make_token(payload: dict, secret=SECRET, algorithm: str = "RS256", headers=None) -> str:
    return pyjwt.encode(payload, secret, algorithm=algorithm,headers={"kid":KID,**(headers or {})})


def _valid_payload(sub: str = "user_jwt_alpha") -> dict:
    now=int(time.time())
    return {
        "sub": sub, "exp": now+60, "iat": now, "nbf": now-1,
        "iss": ISSUER, "azp":PARTY, "sid":"sess_synthetic",
        "email": f"{sub}@example.com",
    }


@pytest.fixture(autouse=True)
def _isolated_users(tmp_path, monkeypatch):
    """Redirect per-user storage to a temp dir and reset caches between tests."""
    monkeypatch.setattr(user_storage_mod, "USERS_ROOT_DIR", tmp_path / "users")
    user_storage_mod._USER_CONTEXT_CACHE.clear()
    yield
    user_storage_mod._USER_CONTEXT_CACHE.clear()


@pytest.fixture
def prod_mode(monkeypatch):
    """Force production JWT authentication for the duration of a test."""
    monkeypatch.setattr(auth_mod, "AUTH_MODE", "prod")
    monkeypatch.setattr(auth_mod, "JWT_SECRET", PUBLIC_KEY)
    monkeypatch.setattr(auth_mod, "JWT_ISSUER", ISSUER)
    monkeypatch.setattr(auth_mod, "JWT_AUTHORIZED_PARTIES", PARTY)
    monkeypatch.setattr(auth_mod, "JWT_AUDIENCE", "")
    yield

@pytest.fixture
def prod_mode_no_secret(monkeypatch):
    """AUTH_MODE=prod but JWT_SECRET unset -> must fail closed (reject all)."""
    monkeypatch.setattr(auth_mod, "AUTH_MODE", "prod")
    monkeypatch.setattr(auth_mod, "JWT_SECRET", "")
    yield


def test_prod_mode_without_configured_secret_fails_closed(prod_mode_no_secret):
    """If AUTH_MODE=prod but JWT_SECRET is missing, every request is rejected
    (never fall back to trusting x-user-id)."""
    resp = client.get("/api/workspaces", headers={"x-user-id": "attacker"})
    assert resp.status_code == 401
    resp = client.get("/api/workspaces")
    assert resp.status_code == 401


# --- 1. Development mode authentication ------------------------------------


def test_dev_mode_requires_x_user_id_header():
    resp = client.get("/api/workspaces")
    assert resp.status_code == 401
    assert "x-user-id" in resp.json().get("detail", "").lower()


def test_dev_mode_accepts_x_user_id_header():
    resp = client.get("/api/workspaces", headers={"x-user-id": "dev_user"})
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


# --- 2. JWT verification (production mode) ---------------------------------


def test_prod_mode_requires_bearer_token(prod_mode):
    resp = client.get("/api/workspaces")
    assert resp.status_code == 401


def test_prod_mode_accepts_valid_token(prod_mode):
    token = _make_token(_valid_payload())
    resp = client.get("/api/workspaces", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


def test_prod_mode_rejects_forged_signature(prod_mode):
    token = _make_token(_valid_payload(), secret=OTHER_SECRET)
    resp = client.get("/api/workspaces", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


def test_prod_mode_rejects_expired_token(prod_mode):
    payload = _valid_payload()
    payload["exp"] = int(time.time()) - 60  # expired
    token = _make_token(payload)
    resp = client.get("/api/workspaces", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


def test_prod_mode_rejects_none_algorithm(prod_mode):
    token = _make_token(_valid_payload(), secret=None, algorithm="none")
    resp = client.get("/api/workspaces", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


def test_prod_mode_rejects_missing_exp_claim(prod_mode):
    payload = {"sub": "jwt_user_alpha"}  # no exp claim
    token = _make_token(payload)
    resp = client.get("/api/workspaces", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401


# --- 3. Workspace ownership enforcement (IDOR prevention) -------------------


def test_create_workspace_records_owner():
    resp = client.post(
        "/api/workspaces",
        json={"name": "Alpha Private", "description": "secret space"},
        headers={"x-user-id": "user_alpha"},
    )
    assert resp.status_code == 200
    ws = resp.json()
    # Verify ownership is persisted via the repo
    ctx = user_storage_mod.get_user_context("user_alpha")
    stored = ctx.repo.get_workspace(ws["id"])
    assert stored["owner_user_id"] == "user_alpha"


def test_list_workspaces_scoped_to_owner():
    client.post(
        "/api/workspaces",
        json={"name": "Alpha's space"},
        headers={"x-user-id": "user_alpha"},
    )
    client.post(
        "/api/workspaces",
        json={"name": "Beta's space"},
        headers={"x-user-id": "user_beta"},
    )
    alpha_ids = {w["id"] for w in client.get("/api/workspaces", headers={"x-user-id": "user_alpha"}).json()}
    beta_ids = {w["id"] for w in client.get("/api/workspaces", headers={"x-user-id": "user_beta"}).json()}
    assert alpha_ids
    assert beta_ids
    assert alpha_ids.isdisjoint(beta_ids)


def test_cross_user_workspace_access_returns_404():
    """IDOR: user_beta must not read or query user_alpha's workspace."""
    created = client.post(
        "/api/workspaces",
        json={"name": "Alpha private docs"},
        headers={"x-user-id": "user_alpha"},
    ).json()
    ws_id = created["id"]

    # Every workspace-scoped read/query from another user must 404
    for method, path in [
        ("get", f"/api/workspaces/{ws_id}/health"),
        ("get", f"/api/workspaces/{ws_id}/discoveries"),
        ("get", f"/api/workspaces/{ws_id}/documents"),
        ("get", f"/api/workspaces/{ws_id}/claims"),
        ("get", f"/api/workspaces/{ws_id}/entities"),
        ("get", f"/api/workspaces/{ws_id}/timeline"),
        ("get", f"/api/workspaces/{ws_id}/rules"),
        ("post", f"/api/workspaces/{ws_id}/rules"),
        ("post", f"/api/workspaces/{ws_id}/query"),
    ]:
        kwargs = {"headers": {"x-user-id": "user_beta"}}
        if method == "post" and path.endswith("/query"):
            kwargs["json"] = {"query": "What is inside?"}
        elif method == "post" and path.endswith("/rules"):
            kwargs["json"] = {"rule_type": "constraint", "rule_key": "k", "rule_value": "v"}
        resp = getattr(client, method)(path, **kwargs)
        assert resp.status_code == 404, f"{method.upper()} {path}: {resp.status_code} {resp.text}"


def test_workspace_owner_can_access_own_workspace():
    created = client.post(
        "/api/workspaces",
        json={"name": "Alpha docs"},
        headers={"x-user-id": "user_alpha"},
    ).json()
    ws_id = created["id"]
    resp = client.get(f"/api/workspaces/{ws_id}/health", headers={"x-user-id": "user_alpha"})
    assert resp.status_code == 200


def test_enforce_ownership_helper_rejects_foreign_owner(tmp_path):
    """Direct unit test of the ownership check (shared-DB scenario)."""
    from app.knowledge.db import ensure_schema
    from app.knowledge.repository import KnowledgeRepository

    db_path = str(tmp_path / "shared.db")
    ensure_schema(db_path)
    repo = KnowledgeRepository(db_path=db_path)
    ws = repo.create_workspace("Owner alpha ws", owner_user_id="alpha")

    # Foreign user must be rejected with 404 (no existence leakage)
    with pytest.raises(WorkspaceOwnershipError):
        enforce_workspace_ownership(AuthUser(user_id="beta"), ws["id"], repo)

    # Owner passes
    enforce_workspace_ownership(AuthUser(user_id="alpha"), ws["id"], repo)
    # Nonexistent workspace raises
    with pytest.raises(WorkspaceOwnershipError):
        enforce_workspace_ownership(AuthUser(user_id="alpha"), "ws_missing", repo)


def test_enforce_ownership_helper_rejects_ownerless_legacy_workspaces(tmp_path):
    """Ownerless legacy rows must be migrated by an administrator, not claimed by a caller."""
    from app.knowledge.db import ensure_schema
    from app.knowledge.repository import KnowledgeRepository

    db_path = str(tmp_path / "legacy.db")
    ensure_schema(db_path)
    repo = KnowledgeRepository(db_path=db_path)
    ws = repo.create_workspace("Legacy ws")  # no owner_user_id (legacy call path)

    with pytest.raises(WorkspaceOwnershipError):
        enforce_workspace_ownership(AuthUser(user_id="alpha"), ws["id"], repo)
        

@pytest.mark.parametrize("subject",["", "alpha.dot", "a"*65])
def test_reject_colliding_or_empty_subject(prod_mode,subject):
    assert client.get("/api/workspaces",headers={"Authorization":"Bearer "+_make_token(_valid_payload(subject))}).status_code==401

def test_verified_jwt_direct_and_stream_scope(prod_mode):
    owner={"Authorization":"Bearer "+_make_token(_valid_payload("owner_alpha"))}
    other={"Authorization":"Bearer "+_make_token(_valid_payload("owner_beta"))}
    ws=client.post("/api/workspaces",headers=owner,json={"name":"Synthetic JWT case"}).json()["id"]
    url=f"/api/workspaces/{ws}/query"
    question={"query":"Unknown Orion budget"}
    assert client.post(url,headers=owner,json=question).status_code==200
    assert client.post(url+"/stream",headers=owner,json=question).status_code==200
    assert client.post(url,headers=other,json=question).status_code==404
    assert client.post(url+"/stream",headers=other,json=question).status_code==404


@pytest.mark.parametrize("env,expected",[
    ({}, "prod"),
    ({"AUTH_MODE":"typo"}, "prod"),
    ({"AUTH_MODE":"prod"}, "prod"),
    ({"AUTH_MODE":"dev"}, "dev"),
    ({"AUTH_MODE":"dev","RENDER":"true"}, "prod"),
    ({"AUTH_MODE":"dev","RENDER_SERVICE_ID":"srv-synthetic"}, "prod"),
    ({"RENDER_SERVICE_ID":"srv-synthetic"}, "prod"),
])
def test_auth_mode_fail_closed_default_and_hosted(env,expected):
    assert auth_mod.resolve_auth_mode(env)==expected

@pytest.mark.parametrize("configured_mode",[None,"typo","prod"])
def test_closed_mode_cannot_use_identity_header(monkeypatch,configured_mode):
    monkeypatch.setattr(auth_mod,"AUTH_MODE",auth_mod.resolve_auth_mode({"AUTH_MODE":configured_mode}))
    monkeypatch.setattr(auth_mod,"JWT_SECRET","")
    response=client.get("/api/workspaces",headers={"x-user-id":"synthetic_header"})
    assert response.status_code==401

def test_hosted_even_explicit_dev_cannot_use_identity_header(monkeypatch):
    monkeypatch.setattr(auth_mod,"AUTH_MODE",auth_mod.resolve_auth_mode({"AUTH_MODE":"dev","RENDER":"true"}))
    monkeypatch.setattr(auth_mod,"JWT_SECRET","")
    response=client.get("/api/workspaces",headers={"x-user-id":"synthetic_header"})
    assert response.status_code==401

@pytest.mark.parametrize("claim,value",[
    ("iss","https://wrong.example.test"),
    ("azp","https://wrong.example.test"),
    ("sid","machine_synthetic"),
    ("sts","pending"),
    ("nbf",int(time.time())+3600),
])
def test_clerk_claim_scope_rejects_wrong_context(prod_mode,claim,value):
    token=_make_token({**_valid_payload(),claim:value})
    assert client.get("/api/workspaces",headers={"Authorization":"Bearer "+token}).status_code==401

def test_clerk_explicit_audience(prod_mode,monkeypatch):
    monkeypatch.setattr(auth_mod,"JWT_AUDIENCE","trustlens")
    valid=_make_token({**_valid_payload(),"aud":"trustlens"})
    wrong=_make_token({**_valid_payload(),"aud":"other"})
    assert client.get("/api/workspaces",headers={"Authorization":"Bearer "+valid}).status_code==200
    assert client.get("/api/workspaces",headers={"Authorization":"Bearer "+wrong}).status_code==401

def test_missing_authorized_parties_fails_closed(prod_mode,monkeypatch):
    monkeypatch.setattr(auth_mod,"JWT_AUTHORIZED_PARTIES","")
    assert client.get("/api/workspaces",headers={"Authorization":"Bearer "+_make_token(_valid_payload())}).status_code==401

def test_missing_issuer_fails_closed(prod_mode,monkeypatch):
    monkeypatch.setattr(auth_mod,"JWT_ISSUER","")
    assert client.get("/api/workspaces",headers={"Authorization":"Bearer "+_make_token(_valid_payload())}).status_code==401

def test_jwks_configured_origin_and_cache_only(prod_mode,monkeypatch):
    monkeypatch.setattr(auth_mod,"JWT_SECRET","")
    jwk=pyjwt.PyJWK.from_dict({**__import__("json").loads(pyjwt.algorithms.RSAAlgorithm.to_jwk(SECRET.public_key())),"kid":KID,"alg":"RS256","use":"sig"})
    calls=[]
    class Client:
        def get_jwk_set(self,refresh=False):
            calls.append(refresh)
            return type("Set",(),{"keys":[jwk]})()
    def cached(issuer):
        calls.append(issuer)
        return Client()
    monkeypatch.setattr(auth_mod,"_jwks_client",cached)
    assert client.get("/api/workspaces",headers={"Authorization":"Bearer "+_make_token(_valid_payload())}).status_code==200
    assert calls==[ISSUER,False]
    assert client.get("/api/workspaces",headers={"Authorization":"Bearer "+_make_token(_valid_payload(),headers={"kid":"unknown"})}).status_code==401
    assert calls==[ISSUER,False,ISSUER,False]
    bad=_make_token(_valid_payload(),headers={"jku":"https://malicious.example.test/key"})
    assert client.get("/api/workspaces",headers={"Authorization":"Bearer "+bad}).status_code==401
    assert calls==[ISSUER,False,ISSUER,False]

def test_public_demo_no_auth_no_provider_or_storage(prod_mode,monkeypatch):
    def forbidden(*a,**k):raise AssertionError("private context must not load")
    monkeypatch.setattr(auth_mod,"get_user_context",forbidden)
    for case in ("review","missing","unrelated"):
        r=client.get("/api/demo/"+case)
        assert r.status_code==200
    assert client.get("/api/workspaces",headers={"x-user-id":"synthetic_header"}).status_code==401
    assert not user_storage_mod.USERS_ROOT_DIR.exists()

def test_dev_remote_peer_or_forwarded_header_refused(monkeypatch):
    monkeypatch.setattr(auth_mod,"AUTH_MODE","dev")
    alien=TestClient(app,base_url="http://localhost",client=("203.0.113.9",50000))
    assert alien.get("/api/workspaces",headers={"x-user-id":"synthetic_header"}).status_code==401
    assert client.get("/api/workspaces",headers={"x-user-id":"synthetic_header","x-forwarded-for":"203.0.113.9"}).status_code==401

def test_jwks_error_backoff(prod_mode,monkeypatch):
    monkeypatch.setattr(auth_mod,"JWT_SECRET","")
    monkeypatch.setattr(auth_mod,"_jwks_retry_after",{})
    calls=[]
    class Offline:
        def get_jwk_set(self,refresh=False):
            calls.append(refresh)
            raise OSError("synthetic unavailable")
    monkeypatch.setattr(auth_mod,"_jwks_client",lambda issuer:Offline())
    hdr={"Authorization":"Bearer "+_make_token(_valid_payload())}
    assert client.get("/api/workspaces",headers=hdr).status_code==401
    assert client.get("/api/workspaces",headers=hdr).status_code==401
    assert calls==[False]


def test_auth_diagnostics_bounded_static_categories_without_sensitive_output(prod_mode,monkeypatch,caplog):
    monkeypatch.setattr(auth_mod,"_auth_diagnostic_after",{})
    monkeypatch.setattr(auth_mod,"monotonic",lambda:100.0)
    token=_make_token({**_valid_payload(),"azp":"https://private-origin.example.test"})
    headers={"Authorization":"Bearer "+token}
    with caplog.at_level("WARNING",logger="trustlens.auth"):
        for _ in range(3):
            response=client.get("/api/workspaces",headers=headers)
            assert response.status_code==401 and response.json()["detail"]=="Invalid or expired token."
        auth_mod._auth_diagnostic("arbitrary-sensitive-value")
        auth_mod._auth_diagnostic("different-arbitrary-sensitive-value")
    messages=[r.getMessage() for r in caplog.records if r.name=="trustlens.auth"]
    assert messages==["JWT request refused; category=AUTHORIZED_PARTY_MISMATCH","JWT request refused; category=JWT_VALIDATION_OTHER"]
    assert token not in caplog.text and "private-origin" not in caplog.text and "arbitrary-sensitive-value" not in caplog.text
    assert len(auth_mod._auth_diagnostic_after)<=len(auth_mod._AUTH_DIAGNOSTIC_REASONS)


def test_auth_diagnostics_issuer_audience_expiry_signature_and_configuration_fail_closed(prod_mode,monkeypatch,caplog):
    monkeypatch.setattr(auth_mod,"_auth_diagnostic_after",{})
    scenarios=[
        ({**_valid_payload(),"iss":"https://incorrect.example.test"},SECRET,"ISSUER_MISMATCH"),
        ({**_valid_payload(),"aud":"unexpected"},SECRET,"AUDIENCE_MISMATCH"),
        ({**_valid_payload(),"exp":int(time.time())-60},SECRET,"TOKEN_EXPIRED"),
        (_valid_payload(),OTHER_SECRET,"PINNED_SIGNATURE_INVALID"),
        ({key:value for key,value in _valid_payload().items() if key!="sid"},SECRET,"REQUIRED_CLAIM_MISSING"),
    ]
    with caplog.at_level("WARNING",logger="trustlens.auth"):
        for payload,key,reason in scenarios:
            token=_make_token(payload,secret=key)
            response=client.get("/api/workspaces",headers={"Authorization":"Bearer "+token})
            assert response.status_code==401 and reason in caplog.text and token not in caplog.text
        monkeypatch.setattr(auth_mod,"JWT_AUTHORIZED_PARTIES","")
        response=client.get("/api/workspaces",headers={"Authorization":"Bearer "+_make_token(_valid_payload())})
        assert response.status_code==401 and "CONFIG_INVALID" in caplog.text


def test_diagnostic_distinguishes_pinned_key_and_jwks_unavailability(prod_mode,monkeypatch,caplog):
    monkeypatch.setattr(auth_mod,"_auth_diagnostic_after",{})
    monkeypatch.setattr(auth_mod,"JWT_SECRET","synthetic-invalid-public-key")
    token=_make_token(_valid_payload())
    with caplog.at_level("WARNING",logger="trustlens.auth"):
        assert client.get("/api/workspaces",headers={"Authorization":"Bearer "+token}).status_code==401
        assert "PINNED_KEY_INVALID" in caplog.text
        monkeypatch.setattr(auth_mod,"JWT_SECRET","")
        monkeypatch.setattr(auth_mod,"_jwks_retry_after",{})
        class Offline:
            def get_jwk_set(self,refresh=False):
                raise OSError("sensitive-synthetic-jwks-error")
        monkeypatch.setattr(auth_mod,"_jwks_client",lambda issuer:Offline())
        for _ in range(2):
            assert client.get("/api/workspaces",headers={"Authorization":"Bearer "+token}).status_code==401
        assert "JWKS_FETCH_UNAVAILABLE" in caplog.text and "JWKS_BACKOFF" in caplog.text
        assert "synthetic-invalid-public-key" not in caplog.text and "sensitive-synthetic-jwks-error" not in caplog.text
