"""Synthetic, non-network Workspace MCP approval state machine.

Never registered as an application route. The future trusted host must supply a
verified owner/session, durable reservation, reviewed version/intent and provider
consent. This module contains no token acquisition or HTTP implementation.
"""
from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import json
import re
from zoneinfo import ZoneInfo

GMAIL_SCOPE = "https://www.googleapis.com/auth/gmail.send.self"
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events"
IDENTITY_SCOPES = frozenset(("openid", "email"))
SERVICES = {
    "gmail": ("https://gmailmcp.googleapis.com/mcp/v1", "send_message", GMAIL_SCOPE),
    "calendar": ("https://calendarmcp.googleapis.com/mcp/v1", "create_event", CALENDAR_SCOPE),
}
META = {
    "io.modelcontextprotocol/protocolVersion": "2026-07-28",
    "io.modelcontextprotocol/clientInfo": {"name": "TrustLens", "version": "review"},
    "io.modelcontextprotocol/clientCapabilities": {"elicitation": {"form": {}}},
}
_EMAIL = re.compile(r"^[A-Za-z0-9._+%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}$")
_MAX_ROUNDS = 1


class Unavailable(ValueError):
    pass


def _canon(data):
    return json.dumps(data, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def _digest(data):
    return hashlib.sha256(_canon(data).encode()).hexdigest()


@dataclass(frozen=True)
class FixtureIdentity:
    """Test-only representation, not evidence of OAuth or account identity."""
    owner: str
    workspace: str
    session: str
    email: str
    scopes: frozenset
    expires_at: float
    synthetic: bool = True


@dataclass(frozen=True)
class Intent:
    owner: str
    workspace: str
    session: str
    source_version: str
    service: str
    arguments_json: str

    @property
    def digest(self):
        return _digest(vars(self))


def _identity(identity, service, now):
    if service not in SERVICES or identity.synthetic is not True:
        raise Unavailable("Only synthetic provider fixtures are supported")
    if not all((identity.owner, identity.workspace, identity.session)):
        raise Unavailable("Missing identity binding")
    if identity.expires_at <= now:
        raise Unavailable("Fixture identity expired")
    if not _EMAIL.fullmatch(identity.email):
        raise Unavailable("Fixture identity invalid")
    if identity.scopes != IDENTITY_SCOPES | {SERVICES[service][2]}:
        raise Unavailable("Exact service scope is required")


def self_reminder(identity, source_version, now):
    _identity(identity, "gmail", now)
    args = {
        "to": [identity.email],
        "subject": "TrustLens: review an evidence request",
        "body": "Open TrustLens to review your pending evidence request.",
        "includeSignature": False,
    }
    return Intent(identity.owner, identity.workspace, identity.session,
                  source_version, "gmail", _canon(args))


def private_review_event(identity, source_version, start, end, zone, now):
    _identity(identity, "calendar", now)
    # Only explicitly selected local date/time and IANA zone are supported.
    # Reject DST-ambiguous/nonexistent wall times rather than guessing.
    if not isinstance(zone, str) or not 1 <= len(zone) <= 80:
        raise Unavailable("Explicit time zone required")
    try:
        tz = ZoneInfo(zone)
        a, b = (datetime.fromisoformat(value) for value in (start, end))
        if any(x.tzinfo is not None or x.isoformat(timespec="seconds") != v
               for x, v in ((a, start), (b, end))):
            raise ValueError()
        if any(x.replace(tzinfo=tz, fold=0).utcoffset() !=
               x.replace(tzinfo=tz, fold=1).utcoffset() for x in (a, b)):
            raise ValueError()
        if not 0 < (b-a).total_seconds() <= 3600:
            raise ValueError()
    except (ValueError, TypeError, KeyError) as exc:
        raise Unavailable("Invalid or ambiguous private event time") from exc
    args = {
        "calendarId": "primary",
        "summary": "TrustLens: review evidence",
        "startTime": start, "endTime": end, "timeZone": zone,
        "visibility": "private", "notificationLevel": "NONE",
        "useDefaultReminders": False, "addGoogleMeetUrl": False,
    }
    return Intent(identity.owner, identity.workspace, identity.session,
                  source_version, "calendar", _canon(args))


@dataclass
class SyntheticRun:
    """At most one initial call, then only explicit reviewed continuations.

    Transport is fixture-only; untrusted provider text must be presented as text
    in a trusted UI, never fed to a model or executed. No persistence here.
    """
    intent: Intent
    identity: FixtureIdentity
    created_at: float
    state: str = "review"
    rounds: int = 0
    request_state: str | None = field(default=None, repr=False)
    prompt: dict | None = field(default=None, repr=False)
    responses: dict = field(default_factory=dict, repr=False)
    request_id: int = 0

    def _bound(self, identity, source_version, now):
        _identity(identity, self.intent.service, now)
        if identity != self.identity or source_version != self.intent.source_version:
            raise Unavailable("Owner, session or source changed")
        if now < self.created_at or now - self.created_at > 300:
            raise Unavailable("Review expired")
        # Rebuild the only allowed tool arguments from the verified identity.
        if self.intent.service == "gmail":
            expected = self_reminder(identity, source_version, now)
        else:
            args = json.loads(self.intent.arguments_json)
            expected = private_review_event(identity, source_version, args.get("startTime"),
                                           args.get("endTime"), args.get("timeZone"), now)
        if self.intent != expected:
            raise Unavailable("Intent is not the fixed reviewed action")

    def initial(self, identity, source_version, now, approved_digest):
        if self.state != "review":
            raise Unavailable("Initial call already reserved")
        self._bound(identity, source_version, now)
        if approved_digest != self.intent.digest:
            raise Unavailable("Exact local review required")
        return self._request()

    def _request(self):
        # Reserve the operation before constructing output. A lost result must
        # become uncertain; there is no resend/reset method.
        self.state = "inflight"
        self.request_id += 1
        endpoint, name, _ = SERVICES[self.intent.service]
        params = {"name": name, "arguments": json.loads(self.intent.arguments_json),
                  "_meta": json.loads(_canon(META))}
        if self.request_state is not None:
            params.update(requestState=self.request_state,
                          inputResponses=json.loads(_canon(self.responses)))
        return endpoint, {"jsonrpc": "2.0", "id": self.request_id,
                          "method": "tools/call", "params": params}

    def uncertain(self):
        if self.state != "inflight":
            raise Unavailable("No in-flight action")
        self.state = "uncertain"
        self._clear_prompt()

    def _clear_prompt(self):
        self.request_state = None
        self.prompt = None
        self.responses.clear()

    def ingest(self, response):
        if self.state != "inflight":
            raise Unavailable("No matching in-flight action")
        try:
            if not isinstance(response, dict) or len(_canon(response)) > 32768:
                raise ValueError()
            if response.get("jsonrpc") != "2.0" or response.get("id") != self.request_id:
                raise ValueError()
            result = response.get("result", {})
            if not isinstance(result, dict) or "error" in response:
                raise ValueError()
            if result.get("resultType") == "complete":
                # Trusted host still needs provider-specific success adjudication;
                # never persist opaque Google IDs in this protocol fixture.
                if result.get("isError") is True:
                    self.state = "provider_error"
                elif result.get("isError") in (None, False) and isinstance(result.get("content"), list):
                    self.state = "completed_unverified"
                else:
                    raise ValueError()
                self._clear_prompt()
                return
            if result.get("resultType") != "input_required" or self.rounds >= _MAX_ROUNDS:
                raise ValueError()
            requests = result["inputRequests"]
            opaque = result["requestState"]
            if set(requests) != {"approval_choice"} or not isinstance(opaque, str) or not 1 <= len(opaque) <= 8192:
                raise ValueError()
            req = requests["approval_choice"]
            p = req["params"]
            schema = p["requestedSchema"]
            field = schema["properties"]["approval_choice"]
            choices, labels = field["enum"], field["enumNames"]
            if (req["method"] != "elicitation/create" or p["mode"] != "form"
                    or schema["type"] != "object" or schema["required"] != ["approval_choice"]
                    or set(schema["properties"]) != {"approval_choice"} or field["type"] != "string"
                    or not isinstance(choices, list) or not isinstance(labels, list)
                    or len(choices) != len(labels) or len(set(choices)) != len(choices)
                    or any(c not in {"ALLOW_ONCE","ALLOW_AUDIENCE_ALWAYS","ALLOW_TOOL_ALWAYS","DENY_ONCE"} for c in choices)
                    or not {"ALLOW_ONCE","DENY_ONCE"}.issubset(choices)):
                raise ValueError()
            message, question = p["message"], field["title"]
            if any(not isinstance(v, str) or not v or len(v)>8192 for v in [message,question,*labels]):
                raise ValueError()
            self.rounds += 1
            self.request_state = opaque
            self.prompt = {"message": message, "question": question,
                           "choices": [{"value":c,"label":l} for c,l in zip(choices,labels)
                                       if c in {"ALLOW_ONCE","DENY_ONCE"}]}
            self.state = "awaiting_human"
        except (TypeError, KeyError, ValueError, AttributeError):
            self.state = "uncertain"
            self._clear_prompt()

    def continue_review(self, identity, source_version, now, reviewed_prompt_digest, choice):
        if self.state != "awaiting_human" or self.prompt is None:
            raise Unavailable("No pending human review")
        self._bound(identity, source_version, now)
        if reviewed_prompt_digest != _digest({"prompt":self.prompt,"state":self.request_state,"intent":self.intent.digest}):
            raise Unavailable("Exact provider form review required")
        if choice not in {"ALLOW_ONCE", "DENY_ONCE", "cancel"}:
            raise Unavailable("Only single-call approval or denial is supported")
        self.responses["approval_choice"] = ({"action":"cancel"} if choice == "cancel" else
            {"action":"accept","content":{"approval_choice":choice}})
        self.prompt = None
        return self._request()

    def prompt_digest(self):
        if self.state != "awaiting_human" or self.prompt is None:
            raise Unavailable("No pending review")
        return _digest({"prompt":self.prompt,"state":self.request_state,"intent":self.intent.digest})
