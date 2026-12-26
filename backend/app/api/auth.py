"""Authentication and authorization for TrustLens.

Provides JWT verification (production) and a safe development-mode fallback.
Every workspace-scoped endpoint resolves ownership from the authenticated
user context, preventing IDOR / cross-user access.
"""
import logging
import re
import os
import ipaddress
from time import monotonic, time as wall_time
from functools import lru_cache
from threading import Lock
from urllib.parse import urlsplit
from dataclasses import dataclass, field
from typing import Optional

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.knowledge.user_storage import UserKnowledgeContext, get_user_context
from app.api.pinned_jwks import KID_PATTERN, parse_public_jwks, resolve_pinned_key

logger = logging.getLogger("trustlens.auth")

# --- Configuration ----------------------------------------------------------------

JWT_SECRET = os.getenv("JWT_SECRET", "")
JWT_ISSUER = os.getenv("JWT_ISSUER", "")
JWT_AUDIENCE = os.getenv("JWT_AUDIENCE", "")
JWT_AUTHORIZED_PARTIES = os.getenv("JWT_AUTHORIZED_PARTIES", "")
JWT_PINNED_JWKS = os.getenv("JWT_PINNED_JWKS", "")
JWT_PINNED_JWKS_ISSUER = os.getenv("JWT_PINNED_JWKS_ISSUER", "")
JWT_PINNED_JWKS_ISSUED_AT = os.getenv("JWT_PINNED_JWKS_ISSUED_AT", "")
JWT_PINNED_JWKS_EXPIRES_AT = os.getenv("JWT_PINNED_JWKS_EXPIRES_AT", "")

def _pinned_jwks_requested():
    return bool(JWT_PINNED_JWKS or JWT_PINNED_JWKS_ISSUER or JWT_PINNED_JWKS_ISSUED_AT or JWT_PINNED_JWKS_EXPIRES_AT)

# When AUTH_MODE=dev, the backend trusts the x-user-id header without verifying
# a JWT. This is ONLY for local development and is rejected in production.
def resolve_auth_mode(environ) -> str:
    """Fail closed unless local development mode is explicitly requested.
    
    Render supplies a RENDER or RENDER_SERVICE_ID marker; even explicit dev
    config must not permit header-trusting authentication on hosted service.
    Unknown/missing AUTH_MODE never selects dev.
    """
    hosted = bool(environ.get("RENDER_SERVICE_ID") or environ.get("RENDER"))
    requested = (environ.get("AUTH_MODE") or "").strip().lower()
    return "dev" if requested == "dev" and not hosted else "prod"


AUTH_MODE = resolve_auth_mode(os.environ)
# Clerk session tokens use RS256. Pin the algorithm; rejecting HS/none also
# prevents accepting an attacker-controlled symmetric interpretation of a key.
ALLOWED_ALGORITHMS = ["RS256"]

# Cache a verifier for only configured trusted issuer URLs; bound network
# timeout and no refresh on unknown key IDs until the cache expires.
_jwks_lock = Lock()
_jwks_retry_after = {}

# Operator-only coarse diagnostics. Never include token bytes, claims, keys,
# issuer/party values, URLs, request identifiers or exception messages.
_AUTH_DIAGNOSTIC_INTERVAL = 60.0
_AUTH_DIAGNOSTIC_REASONS = frozenset({
    "CONFIG_INVALID", "TOKEN_INPUT_INVALID", "TOKEN_HEADER_INVALID",
    "JWKS_FETCH_UNAVAILABLE", "JWKS_BACKOFF", "JWKS_KEY_UNAVAILABLE",
    "VERIFICATION_KEY_UNAVAILABLE", "PINNED_KEY_INVALID", "SIGNATURE_INVALID", "PINNED_SIGNATURE_INVALID",
    "ISSUER_MISMATCH", "AUDIENCE_MISMATCH", "REQUIRED_CLAIM_MISSING",
    "TOKEN_EXPIRED", "TOKEN_TIME_INVALID", "TOKEN_PARSE_INVALID",
    "AUTHORIZED_PARTY_MISMATCH", "SESSION_PENDING", "SESSION_ID_INVALID",
    "IDENTITY_SUBJECT_INVALID", "TOKEN_ABSENT", "JWT_VALIDATION_OTHER",
    "PINNED_JWKS_CONFIG_INVALID", "PINNED_JWKS_EXPIRED", "PINNED_JWKS_KEY_UNAVAILABLE",
})
_auth_diagnostic_lock = Lock()
_auth_diagnostic_after = {}

def _auth_diagnostic(reason: str) -> None:
    if reason not in _AUTH_DIAGNOSTIC_REASONS:
        reason = "JWT_VALIDATION_OTHER"
    now = monotonic()
    with _auth_diagnostic_lock:
        if now < _auth_diagnostic_after.get(reason, 0):
            return
        _auth_diagnostic_after[reason] = now + _AUTH_DIAGNOSTIC_INTERVAL
    logger.warning("JWT request refused; category=%s", reason)

def _jwt_failure_category(exc: Exception) -> str:
    # Fixed library exception names only, never exception contents.
    return {
        "ExpiredSignatureError": "TOKEN_EXPIRED",
        "ImmatureSignatureError": "TOKEN_TIME_INVALID",
        "InvalidIssuedAtError": "TOKEN_TIME_INVALID",
        "InvalidIssuerError": "ISSUER_MISMATCH",
        "InvalidAudienceError": "AUDIENCE_MISMATCH",
        "MissingRequiredClaimError": "REQUIRED_CLAIM_MISSING",
        "InvalidSignatureError": "PINNED_SIGNATURE_INVALID" if JWT_SECRET or _pinned_jwks_requested() else "SIGNATURE_INVALID",
        "InvalidKeyError": "PINNED_KEY_INVALID" if JWT_SECRET or _pinned_jwks_requested() else "VERIFICATION_KEY_UNAVAILABLE",
        "DecodeError": "TOKEN_PARSE_INVALID",
        "InvalidAlgorithmError": "TOKEN_HEADER_INVALID",
    }.get(type(exc).__name__, "JWT_VALIDATION_OTHER")

@lru_cache(maxsize=2)
def _jwks_client(issuer: str):
    import jwt
    return jwt.PyJWKClient(issuer + "/.well-known/jwks.json", cache_keys=False,
                          cache_jwk_set=True, lifespan=300, timeout=4)

def _https_origin(value: str) -> str | None:
    try:
        parsed=urlsplit(value)
        if (parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password
            or parsed.path or parsed.query or parsed.fragment or parsed.port not in (None,443)):
            return None
        return value
    except (TypeError,ValueError):
        return None

def _trusted_config():
    issuer=_https_origin(JWT_ISSUER.strip())
    parties={p.strip() for p in JWT_AUTHORIZED_PARTIES.split(",") if p.strip()}
    if not issuer or not parties or not all(_https_origin(p) for p in parties):
        return None
    return issuer, parties


def probe_live_jwks() -> str:
    """Operator-only readiness check during a temporary pin.

    It never verifies a user token, changes the configured pin, or alters
    authorization decisions. Only a fresh HTTPS retrieval from the trusted
    configured issuer is compared with the configured public material.
    """
    config = _trusted_config()
    if AUTH_MODE == "dev" or not _pinned_jwks_requested() or not config:
        return "LIVE_JWKS_PROBE_NOT_CONFIGURED"
    issuer, _ = config
    if JWT_SECRET or JWT_PINNED_JWKS_ISSUER != issuer:
        return "LIVE_JWKS_PROBE_PIN_INVALID"
    try:
        pinned = parse_public_jwks(JWT_PINNED_JWKS)
    except (TypeError, ValueError, UnicodeError, RecursionError, OverflowError):
        return "LIVE_JWKS_PROBE_PIN_INVALID"
    try:
        import jwt
        # No shared verifier state: the probe must prove a fresh fetch, not
        # report a cached result. Same URL and timeout as normal verification.
        client = jwt.PyJWKClient(
            issuer + "/.well-known/jwks.json", cache_keys=False,
            cache_jwk_set=False, timeout=4,
        )
        keyset = client.get_jwk_set(refresh=True)
    except Exception:
        return "LIVE_JWKS_PROBE_UNAVAILABLE"
    try:
        actual = {}
        for jwk in keyset.keys:
            if jwk.algorithm_name != "RS256" or jwk.public_key_use not in ("sig", None):
                continue
            if jwk.key_id in actual or not isinstance(jwk.key_id, str):
                return "LIVE_JWKS_PROBE_INVALID"
            actual[jwk.key_id] = jwk.key.public_numbers()
        if not actual:
            return "LIVE_JWKS_PROBE_INVALID"
        expected = {kid: key.public_numbers() for kid, key in pinned.items()}
        return ("LIVE_JWKS_PROBE_MATCH" if actual == expected
                else "LIVE_JWKS_PROBE_DIFFERENT")
    except (AttributeError, TypeError, ValueError):
        return "LIVE_JWKS_PROBE_INVALID"


def _get_verification_key(issuer: str, kid: str):
    if _pinned_jwks_requested():
        key, reason = resolve_pinned_key(
            raw=JWT_PINNED_JWKS, pin_issuer=JWT_PINNED_JWKS_ISSUER,
            issuer=issuer, issued=JWT_PINNED_JWKS_ISSUED_AT,
            expires=JWT_PINNED_JWKS_EXPIRES_AT, now=wall_time(),
            kid=kid, legacy_pem=bool(JWT_SECRET),
        )
        if reason:
            _auth_diagnostic(reason)
        return key
    if JWT_SECRET:
        # A pinned Clerk RSA PEM public key, not a symmetric secret. Invalid
        # or mismatched keys cause verification failure, never JWKS fallback.
        return JWT_SECRET
    # Retrieve the bounded cache from the configured issuer, never from token
    # iss/jku/x5u; don't refresh per unknown kid (avoids request amplification).
    with _jwks_lock:
        if monotonic() < _jwks_retry_after.get(issuer,0):
            _auth_diagnostic("JWKS_BACKOFF")
            return None
        try:
            keyset=_jwks_client(issuer).get_jwk_set(refresh=False)
        except Exception:
            # On upstream outage, don't amplify arbitrary invalid-token traffic
            # into repeated network requests on every API call.
            _jwks_retry_after[issuer]=monotonic()+30
            _auth_diagnostic("JWKS_FETCH_UNAVAILABLE")
            return None
    matches=[key for key in keyset.keys if key.key_id==kid and key.algorithm_name=="RS256"
             and key.public_key_use in ("sig",None)]
    if len(matches)!=1:
        _auth_diagnostic("JWKS_KEY_UNAVAILABLE")
        return None
    return matches[0].key

security = HTTPBearer(auto_error=False)


@dataclass
class AuthUser:
    """Authenticated user context resolved from a verified JWT or dev-mode header."""

    user_id: str
    email: Optional[str] = None
    name: Optional[str] = None
    is_authenticated: bool = False
    auth_method: str = "anonymous"
    claims: dict = field(default_factory=dict)


class WorkspaceOwnershipError(HTTPException):
    """Raised when a user attempts to access a workspace they do not own."""

    def __init__(self, workspace_id: str):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Workspace '{workspace_id}' not found.",
        )


# --- JWT verification -------------------------------------------------------------

def _verify_jwt(token: str) -> Optional[dict]:
    """Verify Clerk session JWT against trusted configuration; no header fallback."""
    config=_trusted_config()
    if not config:
        _auth_diagnostic("CONFIG_INVALID")
        return None
    if not isinstance(token,str) or len(token)>16384:
        _auth_diagnostic("TOKEN_INPUT_INVALID")
        return None
    issuer,parties=config
    try:
        import jwt
        header=jwt.get_unverified_header(token)
        kid=header.get("kid")
        if header.get("alg")!="RS256" or header.get("typ")!="JWT":
            _auth_diagnostic("TOKEN_HEADER_INVALID")
            return None
        if not isinstance(kid,str) or not KID_PATTERN.fullmatch(kid):
            _auth_diagnostic("TOKEN_HEADER_INVALID")
            return None
        # Ignore all token-supplied key URLs or embedded keys, explicitly
        # reject rather than ever use them.
        if any(k in header for k in ("jku","x5u","jwk","x5c")):
            _auth_diagnostic("TOKEN_HEADER_INVALID")
            return None
        key=_get_verification_key(issuer,kid)
        if key is None:
            _auth_diagnostic("VERIFICATION_KEY_UNAVAILABLE")
            return None
        claims=jwt.decode(token,key,algorithms=ALLOWED_ALGORITHMS,issuer=issuer,
                          audience=JWT_AUDIENCE or None,
                          options={"require":["exp","iat","nbf","iss","sub","azp","sid"]},
                          leeway=5)
        if claims.get("azp") not in parties:
            _auth_diagnostic("AUTHORIZED_PARTY_MISMATCH")
            return None
        if claims.get("sts") == "pending":
            _auth_diagnostic("SESSION_PENDING")
            return None
        sid=claims.get("sid")
        if not isinstance(sid,str) or not sid.startswith("sess_") or len(sid)>128:
            _auth_diagnostic("SESSION_ID_INVALID")
            return None
        return claims
    except Exception as exc:
        _auth_diagnostic(_jwt_failure_category(exc))
        return None


def _extract_bearer_token(
    request: Request, credentials: Optional[HTTPAuthorizationCredentials]
) -> Optional[str]:
    """Extract a Bearer token from the Authorization header or cookie."""
    if credentials and credentials.scheme.lower() == "bearer":
        return credentials.credentials
    # Fallback: check a cookie (Clerk sets __session)
    return request.cookies.get("__session")


# --- Dependencies -----------------------------------------------------------------

async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> AuthUser:
    """
    Resolve the authenticated user.

    Production (AUTH_MODE=prod, JWT_SECRET set):
        - Requires a valid Bearer JWT.
        - user_id is taken from the 'sub' claim.

    Development (AUTH_MODE=dev):
        - Trusts the x-user-id header without cryptographic verification.
        - is_authenticated=False so the UI can show a dev indicator.
    """
    if AUTH_MODE != "dev":
        token = _extract_bearer_token(request, credentials)
        if not token:
            _auth_diagnostic("TOKEN_ABSENT")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Authentication required.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        payload = _verify_jwt(token)
        if payload is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired token.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        subject=payload.get("sub")
        if not isinstance(subject,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",subject):
            _auth_diagnostic("IDENTITY_SUBJECT_INVALID")
            raise HTTPException(status_code=401,detail="Unsupported or missing identity subject.")
        return AuthUser(
            user_id=subject,
            email=payload.get("email"),
            name=payload.get("name"),
            is_authenticated=True,
            auth_method="jwt",
            claims=payload,
        )

    # Development header identity is restricted to direct loopback. Never
    # bind this mode publicly or place it behind a reverse proxy.
    try:
        peer_local=bool(request.client and ipaddress.ip_address(request.client.host).is_loopback)
    except ValueError:
        peer_local=False
    if (not peer_local or request.url.hostname not in ("localhost","127.0.0.1","::1")
        or any(request.headers.get(h) for h in ("forwarded","x-forwarded-for","x-forwarded-host","x-real-ip"))):
        raise HTTPException(status_code=401,detail="Development authentication requires direct loopback.")
    user_id = request.headers.get("x-user-id", "").strip()
    if not user_id or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}",user_id):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="x-user-id header required in development mode.",
        )
    return AuthUser(
        user_id=user_id,
        email=f"{user_id}@dev.local",
        name=user_id,
        is_authenticated=False,
        auth_method="dev",
    )


async def get_current_user_context(
    user: AuthUser = Depends(get_current_user),
) -> UserKnowledgeContext:
    """Resolve the authenticated user's isolated knowledge context."""
    return get_user_context(user.user_id)


# --- Workspace ownership enforcement ---------------------------------------------

def enforce_workspace_ownership(
    user: AuthUser, workspace_id: str, repo
) -> None:
    """
    Verify that the authenticated user owns the given workspace.

    Raises WorkspaceOwnershipError (404) if the workspace does not exist or
    is not owned by the user. Returns None on success.
    """
    ws = repo.get_workspace(workspace_id)
    if ws is None:
        raise WorkspaceOwnershipError(workspace_id)
    owner = ws.get("owner_user_id")
    # No implicit first-caller claim of ownerless records, especially on shared DB.
    if not owner or owner != user.user_id:
        # Return 404 (not 403) to avoid leaking the existence of other users' workspaces
        raise WorkspaceOwnershipError(workspace_id)
    return None
