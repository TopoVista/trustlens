# TrustLens

TrustLens is an evidence-first workspace for working with your own documents.
It ingests text-based source material into a private workspace, extracts claims,
entities, and time anchors, then lets a user ask questions with the supporting
record kept visible. The product is designed around one principle: a generated
answer is not proof; the evidence behind it must remain reviewable.

## Evidence Investigation Studio

The primary experience is a local-first investigation dossier, not invoice reconciliation.
Upload text documents or paste evidence, define up to six separate questions, and run three
bounded passes. Pass 1 ranks passages using BM25 and character-trigram reciprocal-rank fusion.
Pass 2 follows explicitly documented aliases (up to two graph hops) and expands field vocabulary.
Pass 3 searches for alternative reports and records which new passages were obtained before stopping.
The output groups candidate reports by question, compares narrowly recognized numeric fields,
retains unresolved questions, and exposes exact document-relative character offsets and the real
retrieval trace. Export the dossier as JSON; keep originals to independently verify offsets.
This browser path is extractive, not an LLM or semantic entailment engine. No model calls,
remote file uploads or durable storage are required for this path. The authenticated private
workspace at /ask retains its separate provider-free retrieval API and source management.
The old invoice utility is preserved at /invoices, not in primary navigation.

Research influences (not replicas or measured paper benchmarks):
[IRCoT](https://arxiv.org/abs/2212.10509), [Self-RAG](https://arxiv.org/abs/2310.11511),
[GraphRAG](https://arxiv.org/abs/2404.16130), and [RAGChecker](https://arxiv.org/abs/2408.08067).

## Current product capabilities

- Private, owner-scoped workspaces with Clerk-aware browser authentication.
- Direct-text and supported text-file ingestion with a returned document ID,
  declared authority level, ingestion status, and semantic chunk count.
- Evidence-grounded workspace queries with an answer contract for synthesis,
  atomic claims, retrieved evidence, contradictions, and unresolved items.
- A POST-based Server-Sent Events query stream that displays one current,
  backend-reported verification stage while an answer is being prepared.
- Evidence health metrics, proactive discovery signals, a provenance-bearing
  intelligence graph, a chronological timeline, and workspace-specific
  verification policies.
- A React/Vite frontend with an original TrustLens verification visual and an
  evidence-centered review interface.
- Local SQLite storage for development and durable Postgres storage when
  `DATABASE_URL` is configured.

## Architecture

```text
Browser (React / Vite / Clerk)
        |
        | VITE_API_URL, bearer token when configured
        v
FastAPI routes and authorization
        |
        +--> Workspace repository --> SQLite locally or Postgres with DATABASE_URL
        |
        +--> Ingestion: documents -> chunks -> claims/entities/events/evidence links
        |
        +--> Planner -> relevant in-process specialist capabilities -> answer contract
        |
        +--> Optional OpenAI providers for generation, embeddings, and verification
```

The production service does not rely on local PyTorch, Transformers, FAISS,
spaCy, or sentence-transformer runtime dependencies. OpenAI-backed providers
are loaded only when needed, and deterministic fallback behavior supports
degraded operation when a provider is unavailable.

## Local development

Prerequisites: Python 3.11+ (3.12/3.13 also work), Node.js 18+, and optionally
an OpenAI API key for provider-backed analysis.

```powershell
# Backend
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
$env:AUTH_MODE="dev"
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

```powershell
# Frontend, in another terminal
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Set `VITE_API_URL=http://localhost:8000` in `frontend/.env`. For local
development, explicitly opt in with AUTH_MODE=dev only on direct loopback.
Do not expose or reverse-proxy the dev API. See [backend/README.md](backend/README.md).

## Production deployment

`render.yaml` defines a Docker Render web service and a `trustlens-postgres`
database for Blueprint deployments. Vercel should deploy the `frontend`
directory with `VITE_API_URL` set to the deployed Render API URL.

Production authentication is fail-closed. Configure the existing backend
service with AUTH_MODE=prod, JWT_ISSUER (exact verified HTTPS Clerk Frontend API
origin), and JWT_AUTHORIZED_PARTIES (exact comma-separated HTTPS frontend
origins; no wildcard). The server accepts RS256 session JWTs, using the
configured issuer's cached public JWKS or an optional RSA public PEM
(JWT_SECRET legacy variable). Set JWT_AUDIENCE only when it is part of the
verified session token contract. A Clerk Secret Key or shared HS key is not used.
Do not sync a Blueprint or change resources just to repair existing auth.
Verify a real authorized session only after configuration, and verify
unauthenticated requests receive 401 before reopening private features.
The public fixed synthetic demo remains read-only and does not need a login.
This is a portfolio evidence tool, not enterprise production auth certification.
If historical rows have no owner, do not guess ownership or auto-claim them:
administrator-verified ownership restoration is a separately planned migration.

Important: a manually created Render web service does not become durable merely
because this repository contains a Blueprint. Create or connect a Render
Postgres database, set its internal connection string as `DATABASE_URL`, and
redeploy. The live source of truth is `GET /api/me/storage`: durable Postgres
reports `storage_backend: "postgres"` and `durable: true`. SQLite on a Render
free web service is ephemeral.

Never commit `OPENAI_API_KEY`, JWT keys, a `DATABASE_URL`, or a frontend
environment file containing real secrets.

## Verification and tests

```powershell
# From the repository root, in an isolated no-key local environment
$env:AUTH_MODE="dev"
pytest tests -q

# From frontend
npm test
npm run build
```

The frontend confidence helper accepts both a 0-1 ratio and an already scaled
0-100 percentage, then clamps the rendered value to 0-100. This prevents a
valid value such as `94.1` from being displayed as `9410%`.

## Documentation

- [Project architecture](docs/architecture.md)
- [Intelligence graph contract and verification design](docs/INTELLIGENCE_GRAPH.md)
- [Architecture, workflow, RAG, and specialist guide](docs/ARCHITECTURE_WORKFLOW_RAG_AND_AGENTS_GUIDE.md)
- [Implementation status](docs/IMPLEMENTATION_STATUS.md)
- [Render deployment review](docs/RENDER_FREE_AUDIT.md)
- [Render persistence setup](docs/RENDER_PERSISTENCE_SETUP.md)
- [Demo walkthrough](docs/demo.md)
- [Evaluation plan](docs/evaluation.md)
- [Error and limitation register](docs/errors.md)
- [Ablation plan](docs/ablation.md)
- [Historical baseline-output note](docs/baseline_outputs.md)
- [Workflow and interview guide](docs/TrustLens_Project_Workflow_and_Interview_Guide.docx)
- [Top-ten code guide](docs/TrustLens_Top_Ten_Important_Files_Code_Guide.docx)

## Scope and limits

TrustLens is a document evidence-review tool, not a certification of objective
truth. `NOT_SUPPORTED` or `UNRESOLVED` means the available workspace evidence
does not establish a claim; it does not mean the claim is objectively false.
Review source passages for decisions with legal, financial, medical, security,
or other high-stakes consequences.
