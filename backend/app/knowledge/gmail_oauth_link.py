"""Explicit online Gmail consent and account-link review. No send or inbox API."""
from dataclasses import dataclass, field
import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from urllib.parse import urlencode

import jwt

from app.api.pinned_jwks import parse_public_jwks
from app.knowledge.evidence_requests import RequestConflict
from app.knowledge.gmail_reminders import GmailUnavailable, SEND_SCOPE, verify_fixture_identity

AUTH_URL="https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL="https://oauth2.googleapis.com/token"
JWKS_URL="https://www.googleapis.com/oauth2/v3/certs"
REVOKE_URL="https://oauth2.googleapis.com/revoke"
MAX_RESPONSE=32768


@dataclass(frozen=True)
class OAuthConfiguration:
    client_id:str
    redirect_uri:str
    client_secret:str=field(repr=False)


class GoogleOAuthProvider:
    """Synthetic protocol fixture; no default provider network transport."""

    def __init__(self,configuration, request=None):
        self.configuration=configuration
        self._request=request or self._http

    @staticmethod
    def _http(method,url,**kwargs):
        # Provider traffic is deliberately impossible in this review build.
        # Do not restore direct REST as an agent transport. The Workspace
        # AI Tools Addendum requires an independently reviewed MCP migration.
        raise GmailUnavailable("Live Google transport is disabled.")


    def begin(self,state,verifier,nonce):
        c=self.configuration
        challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        return AUTH_URL+"?"+urlencode({"client_id":c.client_id,"redirect_uri":c.redirect_uri,
            "response_type":"code","scope":"openid email "+SEND_SCOPE,"state":state,
            "code_challenge":challenge,"code_challenge_method":"S256","nonce":nonce,
            "access_type":"online","prompt":"consent select_account","include_granted_scopes":"false"})

    def exchange(self,code,verifier):
        c=self.configuration
        try:
            raw,_=self._request("POST",TOKEN_URL,data={"code":code,"code_verifier":verifier,
                "client_id":c.client_id,"client_secret":c.client_secret,"redirect_uri":c.redirect_uri,
                "grant_type":"authorization_code"})
            if not 1<=len(raw)<=MAX_RESPONSE:raise ValueError()
            result=json.loads(raw)
            if not isinstance(result,dict):raise ValueError()
            return result
        except Exception:
            raise GmailUnavailable("Google authorization exchange failed.") from None

    def keys(self):
        try:
            raw,headers=self._request("GET",JWKS_URL)
            if not 1<=len(raw)<=MAX_RESPONSE:raise ValueError()
            parsed=parse_public_jwks(raw.decode())
            cache=headers.get("cache-control","")
            if re.search(r"(?:^|,)\s*(?:no-cache|no-store)(?:\s*,|$)",cache,re.I):raise ValueError()
            match=re.search(r"(?:^|,)\s*max-age=(\d+)(?:\s*,|$)",cache,re.I)
            ttl=min(int(match.group(1)),3600) if match else 60
            if ttl<=0:raise ValueError()
            return parsed,ttl
        except Exception:
            raise GmailUnavailable("Google identity signing keys unavailable.") from None

    def revoke(self,token):
        try:self._request("POST",REVOKE_URL,data={"token":token})
        except Exception:raise GmailUnavailable("Local session removed; provider revocation unconfirmed.") from None


class GoogleKeyCache:
    """Known key lookup; bounded unknown-kid refresh, no expired-key reuse."""
    def __init__(self,provider,now):
        self.provider,self.now=provider,now
        self.keys,self.expires,self.next_refresh={},0,0
        self.lock=threading.Lock()

    def key(self,kid):
        if not isinstance(kid,str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}",kid):
            raise GmailUnavailable("Google identity signing key unavailable.")
        with self.lock:
            now=self.now()
            if self.expires>now and kid in self.keys:return self.keys[kid]
            if now<self.next_refresh:raise GmailUnavailable("Google identity signing key unavailable.")
            self.next_refresh=now+30
            keys,ttl=self.provider.keys()
            self.keys,self.expires=keys,self.now()+ttl
            if kid not in keys:raise GmailUnavailable("Google identity signing key unavailable.")
            return keys[kid]


class OAuthLink:
    """Short-lived, single-process pending review and session; no refresh credentials."""
    def __init__(self,provider,now=time.time,synthetic=False):
        if not synthetic:raise GmailUnavailable("Live Google link is disabled.")
        self.provider,self.now,self.synthetic=provider,now,synthetic
        self.cache=GoogleKeyCache(provider,now)
        self.pending,self.review,self.connected,self.exchange_inflight={},{},{},{}
        self.lock=threading.RLock()

    def _purge(self):
        now=self.now()
        for records in (self.pending,self.review,self.connected):
            for k in list(records):
                if records[k]["expires"]<=now:del records[k]

    def status(self,key):
        with self.lock:
            self._purge()
            r=self.connected.get(key)
            return {"configured":True,"connected":bool(r) and not self.synthetic,
                "link_review_pending":key in self.review,"expires_at":r["expires"] if r else None,
                "mode":"synthetic_connection_fixture" if self.synthetic else "connection_only",
                "send_available":False,**({"synthetic_link_confirmed":bool(r)} if self.synthetic else {})}

    def start(self,key):
        with self.lock:
            self._purge()
            if any(key in d for d in (self.review,self.connected,self.exchange_inflight)):
                raise RequestConflict("Disconnect or finish the existing Gmail review first.")
            if len(self.pending)>=100 and key not in self.pending:raise GmailUnavailable("Too many pending sessions.")
            state,verifier,nonce=(secrets.token_urlsafe(32),secrets.token_urlsafe(64),secrets.token_urlsafe(32))
            self.pending[key]={"state":state,"verifier":verifier,"nonce":nonce,"expires":self.now()+300}
            return self.provider.begin(state,verifier,nonce)

    def complete(self,key,state,code):
        with self.lock:
            self._purge()
            pending=self.pending.get(key)
            if not pending or not hmac.compare_digest(pending["state"],state):
                raise RequestConflict("Invalid or expired Gmail authorization.")
            del self.pending[key]
            if len(self.review)+len(self.connected)+len(self.exchange_inflight)>=100:
                raise GmailUnavailable("Too many active sessions.")
            op=secrets.token_hex(16)
            self.exchange_inflight[key]=op
        token=None
        try:
            result=self.provider.exchange(code,pending["verifier"])
            token=result.get("access_token")
            expiry=result.get("expires_in")
            if (not isinstance(token,str) or not 1<=len(token)<=8192 or result.get("refresh_token")
                    or str(result.get("token_type","")).lower()!="bearer"
                    or type(expiry) is not int or not 30<=expiry<=3600
                    or not isinstance(result.get("id_token"),str) or len(result["id_token"])>16384
                    or not isinstance(result.get("scope"),str)):
                raise GmailUnavailable("Invalid Gmail authorization response.")
            gid=result["id_token"]
            header=jwt.get_unverified_header(gid)
            if header.get("alg")!="RS256":raise GmailUnavailable("Google identity signature invalid.")
            pkey=self.cache.key(header.get("kid"))
            # Obtain candidate subject only from signature-checked claims;
            # the full verifier then validates issuer/audience/nonce/time/email
            # and at_hash for the exact token and owner session.
            claims=jwt.decode(gid,pkey,algorithms=["RS256"],audience=self.provider.configuration.client_id,
                issuer=["https://accounts.google.com","accounts.google.com"],
                options={"verify_exp":False,"verify_iat":False,"verify_nbf":False,"strict_aud":True,"require":["sub"]})
            subject=claims["sub"]
            if not isinstance(subject,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}",subject):
                raise GmailUnavailable("Google identity invalid.")
            identity=verify_fixture_identity(token=gid,access_token=token,scopes=result["scope"].split(),
                public_key=pkey,audience=self.provider.configuration.client_id,expected_nonce=pending["nonce"],
                owner=key[0],workspace=key[1],expected_google_subject=subject,
                expected_verified_email=key[3],now=self.now())
            expires=min(self.now()+expiry-15,identity.expires_at,self.now()+300)
            review_id=secrets.token_hex(16)
            with self.lock:
                if self.exchange_inflight.get(key)!=op:
                    raise GmailUnavailable("Gmail authorization was canceled.")
                self.review[key]={"review_id":review_id,"subject":identity.google_subject,"token":token,
                    "email":identity.email,"expires":expires,
                    "session_expiry":min(self.now()+expiry-15,identity.expires_at)}
            return {"link_review_id":review_id,"verified_email":identity.email,"expires_at":expires,
                    "linked":False,"synthetic":self.synthetic}
        except Exception:
            # Do not activate or preserve a rejected credential; revocation
            # is attempted only for this consent's bounded returned token.
            if isinstance(token,str) and 1<=len(token)<=8192:
                try:self.provider.revoke(token)
                except Exception:pass
            raise GmailUnavailable("Gmail authorization was not verified; not connected.") from None
        finally:
            with self.lock:
                if self.exchange_inflight.get(key)==op:del self.exchange_inflight[key]

    def confirm_link(self,key,review_id):
        with self.lock:
            self._purge()
            old=self.connected.get(key)
            if old and hmac.compare_digest(old["review_id"],review_id):return self.status(key)
            r=self.review.get(key)
            if not r or not hmac.compare_digest(r["review_id"],review_id):
                raise RequestConflict("Gmail account link review expired or changed.")
            del self.review[key]
            self.connected[key]={**r,"expires":r["session_expiry"]}
            return self.status(key)

    def disconnect(self,key):
        with self.lock:
            self.pending.pop(key,None)
            self.exchange_inflight.pop(key,None)
            r=self.review.pop(key,None) or self.connected.pop(key,None)
        if r:self.provider.revoke(r["token"])
        return self.status(key)


def configured_link():
    # Hard release gate. Environment variables, valid-looking credentials,
    # and owner approval cannot turn this synthetic review into a live
    # Google Workspace access tool. An MCP self-scope and real form
    # elicitation implementation requires separate review.
    return None
