"""Synthetic OAuth callback + explicit owner-bound verified account link.

No real credentials, HTTP transport or refresh. This module is dependency-injected
into tests only; authenticated application routes return unavailable by default.
"""
import base64
import hashlib
import hmac
import re
import secrets
import time
from threading import RLock
from urllib.parse import urlencode

import jwt

from app.knowledge.workspace_mcp_review import (
    FixtureIdentity, IDENTITY_SCOPES, SERVICES, Unavailable,
)

CALLBACK = "https://trustlens-alpha.vercel.app/google-workspace-mcp-callback.html"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
JWKS_URL = "https://www.googleapis.com/oauth2/v3/certs"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"

class SyntheticOAuth:
    def __init__(self, *, fixture_transport, client_id, now=time.time):
        self.transport = fixture_transport
        self.client_id = client_id
        self.now = now
        self.lock = RLock()
        self.pending = {}
        self.review = {}
        self.linked = {}

    def _purge(self):
        for records in (self.pending, self.review, self.linked):
            for key, val in list(records.items()):
                if val["expires"] <= self.now():
                    records.pop(key, None)

    def status(self,key,service):
        with self.lock:
            self._purge()
            k=(*key,service)
            phase=("linked" if k in self.linked else "review" if k in self.review else
                   "pending" if k in self.pending else "disconnected")
            return {"phase":phase,"fixture_ready":True,"configured":False,
                    "mode":"synthetic fixture","live_connected":False}

    def start(self, key, service):
        if service not in SERVICES or len(key) != 3 or not all(key):
            raise Unavailable("Invalid owner session or service")
        with self.lock:
            self._purge()
            k=(*key,service)
            if k in self.review or k in self.linked or len(self.pending)>=100:
                raise Unavailable("Finish or disconnect previous link")
            state, verifier, nonce=(secrets.token_urlsafe(32),secrets.token_urlsafe(64),secrets.token_urlsafe(32))
            self.pending[k]={"state":state,"verifier":verifier,"nonce":nonce,"expires":self.now()+300}
            pkce=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
            return AUTH_URL+"?"+urlencode({"client_id":self.client_id,"redirect_uri":CALLBACK,
                "response_type":"code","scope":"openid email "+SERVICES[service][2],"state":state,
                "nonce":nonce,"code_challenge":pkce,"code_challenge_method":"S256",
                "access_type":"online","prompt":"consent select_account","include_granted_scopes":"false"})

    def complete(self,key,service,state,code):
        # Keep lock until exchange is finished; this is a synchronous fixture,
        # not a live network path. Never retain an unverified provider result.
        with self.lock:
            self._purge()
            k=(*key,service)
            pending=self.pending.get(k)
            if not pending or not hmac.compare_digest(pending["state"],state):
                raise Unavailable("Authorization state not found or expired")
            del self.pending[k]
            try:
                result=self.transport(TOKEN_URL,{"code":code,"code_verifier":pending["verifier"],
                    "client_id":self.client_id,"redirect_uri":CALLBACK,"grant_type":"authorization_code"})
                token=result["access_token"]
                scopes=frozenset(result["scope"].split())
                if (scopes != IDENTITY_SCOPES|{SERVICES[service][2]} or result.get("refresh_token")
                    or str(result.get("token_type")).lower()!="bearer" or not isinstance(token,str)
                    or not 1<=len(token)<=8192 or type(result.get("expires_in")) is not int
                    or not 30<=result["expires_in"]<=3600):
                    raise ValueError()
                signed=result["id_token"]
                if not isinstance(signed,str) or len(signed)>16384:raise ValueError()
                header=jwt.get_unverified_header(signed)
                if header.get("alg")!="RS256" or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",header.get("kid","")):
                    raise ValueError()
                # Fixture transport supplies keys from a pinned official URL,
                # never a JWT-provided URL or embedded key.
                jwks=self.transport(JWKS_URL,{})
                keys=[j for j in jwks["keys"] if j.get("kid")==header["kid"] and j.get("kty")=="RSA"]
                if len(keys)!=1 or len(jwks["keys"])>16:raise ValueError()
                pub=jwt.PyJWK.from_dict(keys[0]).key
                claims=jwt.decode(signed,pub,algorithms=["RS256"],audience=self.client_id,
                    issuer=["https://accounts.google.com","accounts.google.com"],
                    options={"verify_exp":False,"verify_iat":False,"verify_nbf":False,"strict_aud":True,
                             "require":["exp","iat","iss","aud","sub","nonce","email","email_verified","at_hash"]})
                now=self.now()
                at_hash=base64.urlsafe_b64encode(hashlib.sha256(token.encode()).digest()[:16]).decode().rstrip("=")
                if (claims["nonce"]!=pending["nonce"] or claims["at_hash"]!=at_hash or claims["email_verified"] is not True
                    or type(claims["exp"]) is not int or type(claims["iat"]) is not int
                    or not now<claims["exp"]<=claims["iat"]+3600 or not now-300<=claims["iat"]<=now+60
                    or not isinstance(claims["sub"],str) or not claims["sub"]
                    or ("nbf" in claims and (type(claims["nbf"]) is not int or claims["nbf"]>now))
                    or ("azp" in claims and claims["azp"]!=self.client_id)
                    or not isinstance(claims["email"],str) or "@" not in claims["email"]):
                    raise ValueError()
                expiry=min(now+result["expires_in"]-15,claims["exp"])
                ident=FixtureIdentity(*key,claims["email"],scopes,expiry)
                rid=secrets.token_hex(16)
                self.review[k]={"identity":ident,"token":token,"id":rid,"expires":min(expiry,now+300)}
                return {"link_review_id":rid,"verified_email":ident.email,"synthetic":True,"linked":False}
            except Exception:
                raise Unavailable("Provider identity could not be verified") from None

    def confirm(self,key,service,review_id):
        with self.lock:
            self._purge()
            k=(*key,service)
            r=self.review.get(k)
            if not r or not hmac.compare_digest(r["id"],review_id):
                raise Unavailable("Account link review expired or changed")
            del self.review[k]
            self.linked[k]={**r,"expires":r["identity"].expires_at}
            return {"synthetic":True,"linked":True,"live_connected":False}

    def identity(self,key,service):
        with self.lock:
            self._purge()
            r=self.linked.get((*key,service))
            if not r:raise Unavailable("No linked fixture identity")
            return r["identity"]

    def disconnect(self,key,service):
        with self.lock:
            k=(*key,service)
            self.pending.pop(k,None)
            r=self.review.pop(k,None) or self.linked.pop(k,None)
            if r:
                # Fixture only. Local data is purged even if revocation fails.
                try:self.transport(REVOKE_URL,{"token":r["token"]})
                except Exception:pass
            return {"synthetic":True,"linked":False,"live_connected":False}
