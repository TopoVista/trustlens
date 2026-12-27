"""Owner-only self reminder handoff. No live provider configuration or transport.

The only runtime in this review increment is an injected synthetic provider
with a locally signature-checked OIDC grant, not a real Google connection.
"""
from dataclasses import dataclass, field
import base64
import hashlib
import hmac
import re
import secrets
import threading
import time
from email.message import EmailMessage
from email import policy

import jwt
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey

from app.knowledge.evidence_requests import EvidenceRequests, RequestConflict, _digest

SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"
SUBJECT = "TrustLens evidence follow-up"
BODY = "You have an evidence follow-up awaiting review. Open TrustLens to review it."
PROVIDER_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")


class GmailUnavailable(Exception):
    pass


@dataclass(frozen=True)
class VerifiedSelf:
    owner: str
    workspace: str
    google_subject: str
    email: str = field(repr=False)
    expires_at: int


def verify_fixture_identity(*, token, access_token, scopes, public_key, audience,
                            expected_nonce, owner, workspace, expected_google_subject,
                            expected_verified_email, now):
    """Verify an injected synthetic JWT; caller owns trusted state, key and account mapping."""
    if not isinstance(public_key, RSAPublicKey) or public_key.key_size < 2048:
        raise GmailUnavailable("Google identity verification unavailable.")
    scopes = {"email" if s == "https://www.googleapis.com/auth/userinfo.email" else s for s in scopes}
    if scopes != {"openid", "email", SEND_SCOPE}:
        raise GmailUnavailable("Gmail grant requires only send and identity scopes.")
    try:
        if not isinstance(token,str) or len(token)>16384 or not isinstance(access_token,str) or len(access_token)>8192:
            raise ValueError()
        claims = jwt.decode(token, public_key, algorithms=["RS256"], audience=audience,
                            issuer=["https://accounts.google.com","accounts.google.com"],
                            options={"verify_exp":False,"verify_iat":False,"verify_nbf":False,
                                     "strict_aud":True,"require":["iss","aud","sub","iat","exp","nonce","email","email_verified","at_hash"]})
        wanted_hash = base64.urlsafe_b64encode(hashlib.sha256(access_token.encode()).digest()[:16]).rstrip(b"=").decode()
        if (not expected_google_subject or claims["sub"] != expected_google_subject
                or claims["email_verified"] is not True or claims["email"] != expected_verified_email
                or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+%-]{0,63}@gmail\.com",expected_verified_email,re.I)
                or not isinstance(expected_nonce,str) or len(expected_nonce)<32
                or not hmac.compare_digest(claims["nonce"],expected_nonce)
                or not hmac.compare_digest(claims["at_hash"],wanted_hash)
                or claims.get("azp",audience)!=audience
                or type(claims["iat"]) is not int or type(claims["exp"]) is not int
                or not claims["iat"]<=now<claims["exp"] or not 0<claims["exp"]-claims["iat"]<=3600
                or ("nbf" in claims and (type(claims["nbf"]) is not int or claims["nbf"]>now))):
            raise ValueError()
    except Exception:
        raise GmailUnavailable("Google identity verification failed.") from None
    return VerifiedSelf(owner,workspace,expected_google_subject,claims["email"],claims["exp"])


class SyntheticGmailSession:
    """Test-only session bound to verified fixture account; no OAuth activation API."""
    def __init__(self, verified, transport, now=time.time):
        self._verified, self._transport, self._now = verified, transport, now
        self._generation = secrets.token_hex(16)
        self._lock = threading.RLock()
        self._reviews = {}

    def _check(self, key, email):
        if (key != (self._verified.owner,self._verified.workspace)
                or email != self._verified.email or self._now() >= self._verified.expires_at):
            raise GmailUnavailable("Verified self-addressed reminder session unavailable.")

    def preview(self,key,email,ticket,version,source_revision):
        with self._lock:
            self._check(key,email)
            self._reviews={k:v for k,v in self._reviews.items() if v["expires_at"]>self._now()}
            if len(self._reviews)>=50:raise GmailUnavailable("Too many pending reminder reviews.")
            review_id=secrets.token_hex(16)
            expires=min(self._now()+300,self._verified.expires_at)
            message={"recipient":self._verified.email,"subject":SUBJECT,"body":BODY}
            review_hash=_digest([key,self._generation,review_id,ticket,version,source_revision,message])
            self._reviews[review_id]={"review_hash":review_hash,"ticket":ticket,"version":version,
                                      "source_revision":source_revision,"expires_at":expires}
            return {"review_id":review_id,"review_hash":review_hash,"message":message,
                    "expires_at":expires,"version":version,"synthetic":True}

    def verify_review(self,key,email,ticket,version,source_revision,review_id,review_hash):
        with self._lock:
            self._check(key,email)
            r=self._reviews.get(review_id)
            if (not r or r["expires_at"]<=self._now() or
                    (r["ticket"],r["version"],r["source_revision"])!=(ticket,version,source_revision)
                    or not secrets.compare_digest(r["review_hash"],review_hash)):
                raise RequestConflict("Reminder preview expired or changed. Review again.")

    def send_fixture(self,key,email):
        with self._lock:
            self._check(key,email)
            m=EmailMessage(policy=policy.SMTP)
            m["To"]=self._verified.email
            m["Subject"]=SUBJECT
            m.set_content(BODY)
            result=self._transport({"raw":base64.urlsafe_b64encode(m.as_bytes()).decode("ascii")})
            if not isinstance(result,dict) or not isinstance(result.get("id"),str) or not PROVIDER_ID.fullmatch(result["id"]):
                raise GmailUnavailable("Synthetic provider result unknown.")
            return result["id"]


class GmailReminders(EvidenceRequests):
    def _current(self,conn,workspace,ticket_id,version):
        row=self._ticket(conn,workspace,ticket_id)
        if row["row_version"]!=version or row["state"] not in ("OPEN","REPLY_RECORDED"):
            raise RequestConflict("Request changed or closed. Review again.")
        if self._source(conn,workspace,row["source_id"],write=True)["revision"]!=row["source_revision"]:
            raise RequestConflict("Source revision changed. Review again.")
        return row["source_revision"]

    def preview(self,workspace,owner,email,ticket,version,session):
        with self._transaction(workspace,owner,write=True) as conn:
            revision=self._current(conn,workspace,ticket,version)
            return session.preview((owner,workspace),email,ticket,version,revision)

    def receipt(self,workspace,owner,ticket):
        with self._transaction(workspace,owner) as conn:
            self._ticket(conn,workspace,ticket)
            row=conn.execute("SELECT request_version,status,provider_message_id FROM gmail_reminders WHERE ticket_id=?",(ticket,)).fetchone()
            return dict(row) if row else None

    def confirm(self,workspace,owner,email,ticket,version,review_id,review_hash,session):
        with self._transaction(workspace,owner,write=True) as conn:
            revision=self._current(conn,workspace,ticket,version)
            session.verify_review((owner,workspace),email,ticket,version,revision,review_id,review_hash)
            old=conn.execute("SELECT request_version,review_hash,status,provider_message_id FROM gmail_reminders WHERE ticket_id=?",(ticket,)).fetchone()
            if old:
                if old["request_version"]!=version or old["review_hash"]!=review_hash:
                    raise RequestConflict("This request already has a reminder receipt. No second submission.")
                return {"status":old["status"],"provider_message_id":old["provider_message_id"],"replayed":True,"synthetic":True}
            conn.execute("INSERT INTO gmail_reminders(ticket_id,request_version,review_hash,status) VALUES(?,?,?,'PENDING_UNKNOWN')",
                         (ticket,version,review_hash))
        # Commit the non-retryable journal reservation before the synthetic
        # transport. No external call occurs while holding a DB transaction.
        try:
            message_id=session.send_fixture((owner,workspace),email)
        except Exception:
            return {"status":"PENDING_UNKNOWN","provider_message_id":None,"replayed":False,"synthetic":True}
        with self._transaction(workspace,owner,write=True) as conn:
            updated=conn.execute("UPDATE gmail_reminders SET status='SYNTHETIC_ACCEPTED',provider_message_id=? WHERE ticket_id=? AND review_hash=? AND status='PENDING_UNKNOWN' RETURNING ticket_id",
                                 (message_id,ticket,review_hash)).fetchone()
            if not updated:raise RequestConflict("Reminder receipt unavailable; do not retry.")
        return {"status":"SYNTHETIC_ACCEPTED","provider_message_id":message_id,"replayed":False,"synthetic":True}
