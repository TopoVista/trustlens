"""Production-image dependency smoke; generated ephemeral RSA only, no I/O."""
import base64
import json

import cryptography
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from app.api.pinned_jwks import parse_public_jwks
from app.main import app


def b64int(value):
    return base64.urlsafe_b64encode(value.to_bytes((value.bit_length() + 7) // 8, "big")).decode().rstrip("=")


def main():
    assert jwt.__version__ == "2.15.1"
    assert cryptography.__version__ == "51.0.1"
    assert jwt.algorithms.has_crypto
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    numbers = key.public_key().public_numbers()
    kid = "ins_synthetic:jwk_build_smoke"
    jwks = json.dumps({"keys": [{"kty": "RSA", "alg": "RS256", "use": "sig",
                                "kid": kid, "n": b64int(numbers.n), "e": b64int(numbers.e)}]})
    public_key = parse_public_jwks(jwks)[kid]
    token = jwt.encode({"sub": "synthetic-build-smoke"}, key, algorithm="RS256", headers={"kid": kid})
    decoded = jwt.decode(token, public_key, algorithms=["RS256"])
    assert decoded["sub"] == "synthetic-build-smoke"
    assert app.title == "TrustLens API"
    print("Auth dependency smoke: exact PyJWT/cryptography, RSA round trip, pinned JWK parser and app import passed.")


if __name__ == "__main__":
    main()
