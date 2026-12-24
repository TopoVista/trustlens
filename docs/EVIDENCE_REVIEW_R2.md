# R2 candidate — evidence review, not general RAG

Private branch only. No deploy. R1 checkpoint retained separately. Build on
the exact original public source c24764720b9403156fa4b67b5f02b19208a453e8.

## Real 90-second demonstration
1. Open synthetic demo, no account and no model key. Two invented sources.
2. Ask approved Atlas deadline and budget, conflicts, implementation status.
   The memo reports Feb 22 and explicitly approved USD 95,000; the draft
   reports Feb 15, proposed USD 120,000. The date is not explicitly approved
   in either source; the implementation is unknown. Eligible recognized-field
   coverage 1/3, not a probability of truth. Different reported values remain
   visible even where the source is merely a draft, and no label settles truth.
3. Select each citation and inspect source location, exact sentence, declared
   authority; open conflicts. Ask unrelated question and show abstention.
4. Download unsigned review receipt. It binds every retrieved candidate's
   chunk hash, document content hash where available, query, source labels,
   exact cited spans, coverage, unresolved statements and response.
   SHA-256 detects accidental modification; not signed, cannot authenticate
   issuer or reviewer, no durable reviewer acceptance/decision history.
   Exports contain document excerpts: handle as sensitive data.
5. Discuss QA/PMO procurement review: quickly surface competing versions and
   missing sign-off; a human confirms authority and approval. No legal advice,
   no production procurement data, no general model-superiority claim.

## Disclosed holdout response
Explicit negated and conditional concept gates, year/subject filtering,
narrow direct attribution, implementation predicate matching, no ambiguous
currency-symbol normalization, explicit approved-deadline requirement,
same-document differing values. These are deliberately narrow heuristics
that can over-abstain or miss different syntax. The 9 failures disclosed by
R1 independent reviewer are regression cases, NOT an unseen test. Keep
independent unseen cases separate. The same-document disagreement is also a
regression. R1 coverage expectations were tightened because a date mention
was previously counted as an approved deadline. Source labels only order
reports. Generic excerpt mode remains partial; no broad factual QA promise.

## Auth & deployment boundaries
JWT subject must be exactly 1–64 ASCII alphanumerics, _ or - (the path-safe
identity namespace); reject rather than silently collapse IDs. Missing
owners fail closed. Existing ownerless data requires administrator-mediated
correct ownership migration, never first caller. Synthetic signed JWT
owner/foreign direct and streaming checks run on isolated SQLite, not
production JWT provider or shared Postgres. Dev header mode is local only.
No provider called with keys unset. Existing synchronous top-k retrieval
scans all stored vectors, no large-corpus performance claim. Free Vercel/Render
limits do not guarantee cold start, persistence, concurrency or uptime.
Production gates: institution-verified identity and policy governance;
cross-tenant actual Postgres integration; content provenance and versioning;
bounded uploads and tenant quotas; durable reviewer decisions with RBAC
and signed audit events; ingestion/embedding queues; rate limits; backups;
load tests; browser tests/accessibility; calibrated held-out proposition
entailment and citation verification. No new database/service required for R2
receipt, but real durable review lifecycle is deferred.
