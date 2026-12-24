"""Explicit synthetic local test mode; refuse actual provider/database keys."""
import os

# Tests deliberately exercise dev-only headers and separately switch to
# synthetic signed RSA production fixtures. Never target production data.
if any(os.getenv(k) for k in ("DATABASE_URL","OPENAI_API_KEY","JWT_SECRET")):
    raise RuntimeError("Run TrustLens tests with actual database/provider/auth keys unset.")
os.environ["AUTH_MODE"]="dev"
