"""Opt-in networkless verification; synthetic RSA keys, no actual token/provider."""
import base64
import json
import time

import pytest
from test_security import (
    ISSUER, KID, OTHER_SECRET, SECRET, _isolated_users, _valid_payload,
    auth_mod, client, prod_mode,
)
from app.api.pinned_jwks import MAX_PIN_LIFETIME, parse_public_jwks


def _b64(n):
    return base64.urlsafe_b64encode(n.to_bytes((n.bit_length()+7)//8,"big")).decode().rstrip("=")


def jwk(key,kid):
    numbers=key.public_key().public_numbers()
    return {"kty":"RSA","alg":"RS256","use":"sig","kid":kid,"n":_b64(numbers.n),"e":_b64(numbers.e)}


SECOND="ins_synthetic:jwk_next"


@pytest.fixture
def pinned(prod_mode,monkeypatch):
    now=int(time.time())
    keys=[jwk(SECRET,KID),jwk(OTHER_SECRET,SECOND)]
    monkeypatch.setattr(auth_mod,"JWT_SECRET","")
    monkeypatch.setattr(auth_mod,"JWT_PINNED_JWKS",json.dumps({"keys":keys}))
    monkeypatch.setattr(auth_mod,"JWT_PINNED_JWKS_ISSUER",ISSUER)
    monkeypatch.setattr(auth_mod,"JWT_PINNED_JWKS_ISSUED_AT",str(now-1))
    monkeypatch.setattr(auth_mod,"JWT_PINNED_JWKS_EXPIRES_AT",str(now+600))
    monkeypatch.setattr(auth_mod,"wall_time",lambda:now)
    monkeypatch.setattr(auth_mod,"_auth_diagnostic_after",{})
    def forbidden(*args,**kwargs):
        raise AssertionError("Network fallback must never occur in pinned mode")
    monkeypatch.setattr(auth_mod,"_jwks_client",forbidden)
    return now,keys


def request(key,kid,payload=None,headers=None):
    import jwt
    token=jwt.encode(payload or _valid_payload(),key,algorithm="RS256",headers={"kid":kid,**(headers or {})})
    return client.get("/api/workspaces",headers={"Authorization":"Bearer "+token})


def test_two_active_rotation_keys_colon_and_strict_auth(pinned):
    assert request(SECRET,KID).status_code==200
    assert request(OTHER_SECRET,SECOND).status_code==200
    for r in [
        request(SECRET,SECOND), request(SECRET,"unknown"), request(SECRET,"../../bad"),
        request(SECRET,KID,{**_valid_payload(),"azp":"https://wrong.example.test"}),
        request(SECRET,KID,{**_valid_payload(),"iss":"https://wrong.example.test"}),
        request(SECRET,KID,{**_valid_payload(),"exp":int(time.time())-60}),
        request(SECRET,KID,headers={"jku":"https://untrusted.example.test/jwks"}),
        request(SECRET,KID,{**_valid_payload(),"sub":"unsupported subject"}),
    ]:
        assert r.status_code==401
    assert client.get("/api/workspaces",headers={"x-user-id":"fake"}).status_code==401


@pytest.mark.parametrize("defect",["duplicate_kid","duplicate_json","private_field","wrong_alg","wrong_use",
                                    "missing_key","oversized","invalid_component","empty","too_many","legacy_conflict",
                                    "wrong_issuer","missing_expiry","future_issued","long_lifetime"])
def test_malformed_or_conflicting_pins_refuse_without_fallback(pinned,monkeypatch,defect):
    now,keys=pinned
    raw=json.dumps({"keys":keys})
    if defect=="duplicate_kid": raw=json.dumps({"keys":[keys[0],keys[0]]})
    elif defect=="duplicate_json": raw='{"keys":[],"keys":'+json.dumps(keys)+"}"
    elif defect=="private_field": raw=json.dumps({"keys":[{**keys[0],"d":"secret"}]})
    elif defect=="wrong_alg": raw=json.dumps({"keys":[{**keys[0],"alg":"HS256"}]})
    elif defect=="wrong_use": raw=json.dumps({"keys":[{**keys[0],"use":"enc"}]})
    elif defect=="missing_key": raw=json.dumps({"keys":[{k:v for k,v in keys[0].items() if k!="n"}]})
    elif defect=="oversized": raw=" "*32769
    elif defect=="invalid_component": raw=json.dumps({"keys":[{**keys[0],"e":"A==="}]})
    elif defect=="empty": raw=json.dumps({"keys":[]})
    elif defect=="too_many": raw=json.dumps({"keys":[{**keys[0],"kid":str(i)} for i in range(9)]})
    elif defect=="legacy_conflict": monkeypatch.setattr(auth_mod,"JWT_SECRET","unsupported")
    elif defect=="wrong_issuer": monkeypatch.setattr(auth_mod,"JWT_PINNED_JWKS_ISSUER","https://wrong.example.test")
    elif defect=="missing_expiry": monkeypatch.setattr(auth_mod,"JWT_PINNED_JWKS_EXPIRES_AT","")
    elif defect=="future_issued": monkeypatch.setattr(auth_mod,"JWT_PINNED_JWKS_ISSUED_AT",str(now+1))
    elif defect=="long_lifetime": monkeypatch.setattr(auth_mod,"JWT_PINNED_JWKS_EXPIRES_AT",str(now+MAX_PIN_LIFETIME))
    monkeypatch.setattr(auth_mod,"JWT_PINNED_JWKS",raw)
    r=request(SECRET,KID)
    assert r.status_code==401 and r.json()["detail"]=="Invalid or expired token."


def test_expiry_boundary_and_rotation_removal(pinned,monkeypatch):
    now,keys=pinned
    monkeypatch.setattr(auth_mod,"wall_time",lambda:now+599)
    assert request(SECRET,KID).status_code==200
    monkeypatch.setattr(auth_mod,"wall_time",lambda:now+600)
    assert request(SECRET,KID).status_code==401
    monkeypatch.setattr(auth_mod,"wall_time",lambda:now)
    monkeypatch.setattr(auth_mod,"JWT_PINNED_JWKS",json.dumps({"keys":[keys[1]]}))
    assert request(SECRET,KID).status_code==401
    assert request(OTHER_SECRET,SECOND).status_code==200
    assert parse_public_jwks.cache_info().maxsize==2
