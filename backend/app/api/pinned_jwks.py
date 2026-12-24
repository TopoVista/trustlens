"""Bounded explicitly configured *public* Clerk signing keys; no network."""
import base64
import json
import re
from functools import lru_cache

from cryptography.hazmat.primitives.asymmetric import rsa

MAX_PIN_BYTES = 32 * 1024
MAX_PIN_KEYS = 8
MAX_PIN_LIFETIME = 7 * 24 * 60 * 60
KID_PATTERN = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
_UINT_PATTERN = re.compile(r"[A-Za-z0-9_-]+")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON member")
        result[key] = value
    return result


def _uint(value, max_chars):
    if not isinstance(value, str) or not 1 <= len(value) <= max_chars or not _UINT_PATTERN.fullmatch(value):
        raise ValueError("Invalid public RSA component")
    raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    if not raw or raw[0] == 0 or base64.urlsafe_b64encode(raw).decode().rstrip("=") != value:
        raise ValueError("Noncanonical RSA component")
    return int.from_bytes(raw, "big")


@lru_cache(maxsize=2)
def parse_public_jwks(raw: str):
    """Return keys by exact kid. A single invalid entry fails the entire set."""
    if not isinstance(raw, str) or not raw or len(raw) > MAX_PIN_BYTES or len(raw.encode("utf-8")) > MAX_PIN_BYTES:
        raise ValueError("Invalid pinned JWKS size")
    data = json.loads(raw, object_pairs_hook=_unique)
    if not isinstance(data, dict) or set(data) != {"keys"}:
        raise ValueError("Expected a JWKS object")
    keys = data["keys"]
    if not isinstance(keys, list) or not 1 <= len(keys) <= MAX_PIN_KEYS:
        raise ValueError("Invalid pinned JWKS key count")
    result = {}
    for jwk in keys:
        if (not isinstance(jwk, dict)
            or set(jwk) - {"kty", "kid", "alg", "use", "n", "e", "key_ops"}
            or jwk.get("kty") != "RSA" or jwk.get("alg") != "RS256"
            or jwk.get("use", "sig") != "sig"
            or ("key_ops" in jwk and jwk["key_ops"] != ["verify"])):
            raise ValueError("Invalid RSA verification key metadata")
        kid = jwk.get("kid")
        if not isinstance(kid, str) or not KID_PATTERN.fullmatch(kid) or kid in result:
            raise ValueError("Invalid or duplicate key id")
        n, e = _uint(jwk.get("n"), 1366), _uint(jwk.get("e"), 6)
        if not 2048 <= n.bit_length() <= 8192 or n % 2 != 1 or not 3 <= e < 2**32 or e % 2 != 1:
            raise ValueError("Invalid RSA public key size or exponent")
        result[kid] = rsa.RSAPublicNumbers(e, n).public_key()
    return result


def resolve_pinned_key(*, raw, pin_issuer, issuer, issued, expires, now, kid, legacy_pem=False):
    """Returns key and fixed reason. No fallback, I/O or token-derived key source."""
    if legacy_pem or pin_issuer != issuer or not re.fullmatch(r"[0-9]{10}", issued or "") or not re.fullmatch(r"[0-9]{10}", expires or ""):
        return None, "PINNED_JWKS_CONFIG_INVALID"
    start, end = int(issued), int(expires)
    if not 0 < end - start <= MAX_PIN_LIFETIME or now < start:
        return None, "PINNED_JWKS_CONFIG_INVALID"
    if now >= end:
        return None, "PINNED_JWKS_EXPIRED"
    try:
        keys = parse_public_jwks(raw)
    except (TypeError, ValueError, UnicodeError, RecursionError, OverflowError):
        return None, "PINNED_JWKS_CONFIG_INVALID"
    key = keys.get(kid)
    return (key, None) if key is not None else (None, "PINNED_JWKS_KEY_UNAVAILABLE")
