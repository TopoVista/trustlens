"""Readiness is independent of authentication and fetches only configured JWKS."""
from types import SimpleNamespace
import jwt
from test_pinned_jwks import pinned, jwk, SECOND
from test_security import auth_mod, ISSUER, KID, SECRET, OTHER_SECRET, prod_mode, _isolated_users


def replace_client(monkeypatch, keys=None, error=None):
    calls = []
    class Client:
        def __init__(self, url, **kwargs):
            calls.append((url, kwargs))
        def get_jwk_set(self, refresh=False):
            assert refresh
            if error:
                raise error
            return SimpleNamespace(keys=keys)
    monkeypatch.setattr(jwt, "PyJWKClient", Client)
    return calls


def remote_key(key, kid):
    return jwt.PyJWK.from_dict(jwk(key, kid))


def test_probe_exact_trusted_origin_and_match(pinned, monkeypatch):
    calls = replace_client(monkeypatch, [remote_key(SECRET, KID), remote_key(OTHER_SECRET, SECOND)])
    assert auth_mod.probe_live_jwks() == "LIVE_JWKS_PROBE_MATCH"
    assert calls == [(ISSUER + "/.well-known/jwks.json", {
        "cache_keys": False, "cache_jwk_set": False, "timeout": 4})]


def test_probe_rotation_or_incomplete_set(pinned, monkeypatch):
    replace_client(monkeypatch, [remote_key(SECRET, KID)])
    assert auth_mod.probe_live_jwks() == "LIVE_JWKS_PROBE_DIFFERENT"


def test_probe_does_not_assume_id_equivalence(pinned, monkeypatch):
    replace_client(monkeypatch, [remote_key(OTHER_SECRET, KID), remote_key(SECRET, SECOND)])
    assert auth_mod.probe_live_jwks() == "LIVE_JWKS_PROBE_DIFFERENT"


def test_probe_does_not_modify_pinned_configuration(pinned, monkeypatch):
    prior = auth_mod.JWT_PINNED_JWKS
    replace_client(monkeypatch, error=TimeoutError("do not log raw error"))
    assert auth_mod.probe_live_jwks() == "LIVE_JWKS_PROBE_UNAVAILABLE"
    assert prior == auth_mod.JWT_PINNED_JWKS


def test_probe_skips_invalid_configuration(pinned, monkeypatch):
    calls = replace_client(monkeypatch, [])
    monkeypatch.setattr(auth_mod, "JWT_PINNED_JWKS_ISSUER", "")
    assert auth_mod.probe_live_jwks() == "LIVE_JWKS_PROBE_PIN_INVALID"
    assert not calls


def test_probe_skips_dev_mode(pinned, monkeypatch):
    calls = replace_client(monkeypatch, [])
    monkeypatch.setattr(auth_mod, "AUTH_MODE", "dev")
    assert auth_mod.probe_live_jwks() == "LIVE_JWKS_PROBE_NOT_CONFIGURED"
    assert not calls


def test_hosted_startup_emits_coarse_readiness_without_affecting_auth(pinned, monkeypatch, caplog):
    import logging
    from threading import Event
    import time
    from fastapi.testclient import TestClient
    from app.main import app
    from app.knowledge import db
    monkeypatch.setattr(db, "ensure_schema", lambda: None)
    done = Event()
    def fake_probe():
        done.set()
        return "LIVE_JWKS_PROBE_MATCH"
    monkeypatch.setattr(auth_mod, "probe_live_jwks", fake_probe)
    with caplog.at_level(logging.INFO), TestClient(app):
        assert done.wait(2)
        deadline = time.monotonic() + 2
        while "LIVE_JWKS_PROBE_MATCH" not in caplog.text and time.monotonic() < deadline:
            time.sleep(0.01)
        assert "LIVE_JWKS_PROBE_MATCH" in caplog.text
    assert auth_mod._pinned_jwks_requested()
