# TrustLens backend

The backend is a FastAPI application for workspace-scoped document ingestion,
evidence-oriented analysis. It is designed
to run as one Dockerized Uvicorn process on Render without local ML model
servers or background workers.

## Run locally

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
$env:AUTH_MODE="dev"
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Use `GET /health` to confirm the service is alive and `GET /health/ready` for
a readiness probe.

## Runtime configuration

| Variable | Purpose |
|---|---|
| `AUTH_MODE` | Defaults to `prod`; `dev` requires explicit opt-in and direct loopback, is denied on Render and must never be public or proxied. |
| `JWT_ISSUER` | Required exact trusted HTTPS Clerk Frontend API origin, no trailing slash/path. |
| `JWT_AUTHORIZED_PARTIES` | Required exact comma-separated HTTPS frontend origins; matched against signed azp. No wildcard. |
| `JWT_AUDIENCE` | Optional expected audience, only when configured in the session token contract. |
| `JWT_SECRET` | Optional RSA PUBLIC PEM (legacy name). Empty uses issuer's cached JWKS. Neither Clerk Secret Key nor HS shared secret. RS256 fixed. |
| `CORS_ORIGINS`, `CORS_ORIGIN_REGEX` | Browser origins permitted to call the API. |
| `DATABASE_URL` | Enables durable Postgres. Without it, local development uses per-user SQLite. |
| `OPENAI_API_KEY` | Enables provider-backed generation, embeddings, and verification paths. |
| `OPENAI_MODEL`, `OPENAI_EMBEDDING_MODEL`, `OPENAI_NLI_MODEL` | Optional provider model selection. |
| `NLI_THRESHOLD`, `RETRIEVAL_K`, `CLAIM_RETRIEVAL_K` | Verification and retrieval tuning. |

Do not place any secret in source control or a browser-exposed VITE_ variable.
Unconfigured auth returns 401 for private endpoints; the fixed synthetic demo remains public and read-only.

## Key routes

| Route | Purpose |
|---|---|
| `GET /health`, `GET /health/ready`, `GET /health/memory` | Service probes and lightweight diagnostics. |
| `GET /api/demo/{case}` | Fixed synthetic evidence demo, no workspace/provider calls. |
| `GET /api/me/storage` | Active user storage status. |
| `GET/POST /api/workspaces` | List or create owner-scoped workspaces. |
| `GET /api/workspaces/{id}/health` | Workspace document, claim, graph, and gap summary. |
| `POST/GET /api/workspaces/{id}/documents` | Ingest or list workspace documents. Ingestion returns document ID and authority. |
| `GET /api/workspaces/{id}/discoveries` | Cross-source discovery and review signals. |
| `GET /api/workspaces/{id}/claims`, `/entities`, `/timeline` | Read the enriched evidence record. |
| `GET/POST /api/workspaces/{id}/rules` | Read or add workspace verification rules. |
| `POST /api/workspaces/{id}/query` | Run an evidence-grounded workspace analysis. |
| `POST /api/workspaces/{id}/query/stream` | Run the same analysis over SSE, emitting one current planner-status line followed by the final answer contract. |
| `GET /api/workspaces/{id}/graph`, `/graph/nodes/{node_id}`, `/graph/path` | Read the workspace evidence graph, a node's provenance, or an evidence path. |

The backend exposes the workspace product surface consumed by the React
application. CSV and TSV content is profiled as part of document ingestion;
there is no separate dataset or vendor-assessment API.

## Storage behavior

`app/knowledge/db.py` chooses the storage implementation based on
`DATABASE_URL`. With no URL, `user_storage.py` creates a sanitized user
directory with a private SQLite database. With a URL, the shared repository
API uses Postgres and keeps access isolation at the `owner_user_id` workspace
boundary. Check `/api/me/storage` rather than assuming the deployment mode.

## Tests

From repository root:

```powershell
$env:AUTH_MODE="dev"
pytest tests -q
```

The suite covers authentication and ownership, persistence selection, workspace
routes, ingestion, planner dispatch, graph behavior, CORS, and security.

### Temporary networkless Clerk public-key verification

Only use if the trusted, configured Clerk Frontend API JWKS is unavailable from
the backend. Independently compare the configured exact HTTPS `JWT_ISSUER` with
the Clerk Dashboard instance, then obtain its current public RSA signing keys
from its official `/.well-known/jwks.json` endpoint over valid TLS. Do not inspect
or decode user tokens and never use a Clerk secret key, private RSA material, a
token-supplied URL/key, or a key from another instance.

Opt-in configuration (no production value embedded here):
- `JWT_PINNED_JWKS`: JSON object with the approved public keys; RSA/RS256, signing
  use, exact distinct kid, n/e; maximum 8 keys / 32 KiB. Keep only public fields.
- `JWT_PINNED_JWKS_ISSUER`: exact configured trusted issuer origin.
- `JWT_PINNED_JWKS_ISSUED_AT` and `JWT_PINNED_JWKS_EXPIRES_AT`: operator-reviewed
  UTC Unix seconds (10 digits); validity maximum 7 days, use shorter where feasible.
- Leave `JWT_SECRET` unset in this mode. Any partial/malformed/conflicting pin
  configuration, unknown kid or expired snapshot fails closed with generic 401.
  No fallback to network, legacy PEM, dev headers or alternate issuer.

Record review timestamp and the official source independently; refresh before
expiry. During Clerk signing-key rotation include the current and next approved
public keys, confirm deployment with a normal authorized sign-in, and remove
retired keys promptly. Do not automatically extend or trust expired pins. Treat
key retirement or suspected compromise as an urgent operator update; do not wait
for expiry. When normal egress is verified, remove all four pin settings together
and return to standard cached JWKS verification. The existing issuer, authorized
party, required claims, expiry, RS256 signature and subject/ownership checks remain.
See https://clerk.com/docs/guides/sessions/manual-jwt-verification and
https://clerk.com/docs/guides/sessions/signing-keys .

### Provider-free private review
Workspace ingest and query use local deterministic extraction and feature-hash/keyword retrieval. Private query endpoints (`/query-local` and `/query-local/stream`) do not call external embedding or model providers, regardless of provider keys. Legacy workspace query endpoints share the same local implementation. Responses and receipts declare `LOCAL_HASH_V1`; fixed public sample reports `FIXED_SYNTHETIC`. Cached vectors from other algorithms are recomputed, even at matching dimensions. Local lexical retrieval can miss paraphrases; no claim of semantic completeness. Legacy unrelated provider-backed model utilities are not exposed by this review path. On mixed frontend/backend versions the new UI refuses old query routes. Hosted SQLite storage is temporary without `DATABASE_URL`; retain original source documents and download evidence receipts (not a restore backup).

### Recovering from temporary networkless verification

A hosted instance with a configured temporary public-key pin now performs one
background readiness check per startup against the configured issuer's HTTPS
JWKS endpoint. It uses no session token or API key, does not change the
authentication mode, and emits only a fixed diagnostic category to service
logs. `LIVE_JWKS_PROBE_MATCH` means a fresh normal-path retrieval matched the
configured public keys' identifiers and RSA public numbers. A different,
invalid, timed-out or unavailable result is not grounds to disable verification
or extend the pin.

After a matching result in the actual hosting runtime, the operator may clear
the four `JWT_PINNED_JWKS*` variables to restore the existing issuer-derived
JWKS path. Do this only after preserving any needed workspace data, checking the
current issuer/allowed-party configuration, and confirming that a signed-in
session works normally after redeployment. Never accept expired pinned keys. A
probe from a different computer does not demonstrate connectivity from Render.
