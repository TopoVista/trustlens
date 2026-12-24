# R1: evidence review, not answer certainty

Status: private candidate. No merge or production release. Current default is
a conservative extractive source-report contract. Source authority is declared
by the uploader, not independently certified. The old question response's
confidence field is retained for compatibility at zero in this mode; the UI
shows field coverage, a fraction of explicit requested fields with attributable
evidence, not probability of correctness. Generic lexical excerpts are marked
unresolved rather than advertised as a complete answer.

- Deadline, budget, implementation-status and generic source-excerpt queries:
  exact chunk-local offsets, source document/chunk identifiers, chunk SHA-256,
  declared authority, and source location. A strict subject filter and narrow
  adjacent bare-field inheritance reduce cross-project carryover. Ambiguous
  same-ranked reports, proposed versus approved values, and explicit unknowns
  are not silently resolved. A potential lifecycle difference is not proof of
  contradiction. Prompt-like source statements are not executed; a conservative
  filter excludes recognizable model-control text from selected excerpts.
- The existing provider-retrieval path may still be used if configured. R1
  deliberately suppresses unverified generated answer prose and expensive
  per-query source-claim NLI that did not validate the actual answer. No new
  external APIs, model calls, dependencies, storage services, or deployments.
  A future provider synthesis must independently verify each generated answer
  claim against cited exact spans before the prose can be displayed.
- Public read-only fixed synthetic exercises: GET /api/demo/review,
  /api/demo/missing and /api/demo/unrelated. No workspace data, auth or model
  calls. Frontend source references link to corresponding evidence cards.
- Full dates sort chronologically; graph missing-node path raises 404 rather
  than 500. Existing graph ingestion assertions remain source-reported and
  unresolved; this is intentionally not a persisted contradiction-review queue.

## Acceptance evidence

The independent Atlas fixture uses an OFFICIAL memo (22 February 2027, USD
95,000 approved) and MEDIUM draft (15 February 2027, USD 120,000 proposed).
Existing product returned the memo passage with 100% confidence even for
unrelated Mars, implementation status and explicit gap questions. R1 preserves
both reports and unknown implementation status; no invented approval;
unrelated and missing fact prompts abstain. Tests include reversed ingestion
order, exact source spans/hash/IDs, cross-project retrieval, injection in same
chunk, proposed-only and equal-authority disagreement, timeline chronology,
404 behavior, other-owner read/query denial, fixed public demo and no storage.

## Known limitations and next gates

Not a general semantic question-answerer or independent truth verifier. Narrow
lexical extraction cannot resolve multi-hop, multiple entities, conditional
claims, relative dates, pronouns or arbitrary numbers reliably; candidate
excerpts/abstention are safer than answering confidently. Existing persistent
graph reports, health and review claims need a first-class disposition model,
not fake synchronization. Human review, original raw-document coordinates
beyond chunk-local offsets, source versions/signatures, run/export records,
dataset-scale relevance + citation metrics and provider-backed verification
remain future work. Do not extrapolate this small fixture or assert production
readiness. Browser visual/device verification still required.

## Research rationale

- [ALCE](https://arxiv.org/abs/2305.14627): citation precision and completeness
  need separate evaluation against source text.
- [FEVER](https://arxiv.org/abs/1803.05355): supported/refuted/not-enough-info
  should include the actual evidence, not confidence alone.
- [RAGChecker](https://arxiv.org/abs/2408.08067): retrieval and generation have
  different error mechanisms; assess fine-grained claims.
- [RAGAS faithfulness](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/faithfulness/):
  groundedness is not response relevance.
- [Microsoft GraphRAG query overview](https://microsoft.github.io/graphrag/query/overview/):
  true local graph retrieval combines entities with raw chunks; global search
  is costly, postponed for current free-tier design.
- [Gemini Notebook](https://support.google.com/gemininotebook/answer/16179559):
  click-through citations are competing baseline, not unique differentiation.
- Souradeep's free Agensi skill [Generate Test Cases From Requirements](https://agensi.io/skills/generate-test-cases-from-requirements):
  requirement identifiers R1–R9 in test module; positive, boundary,
  permission and adversarial source-input checks.
