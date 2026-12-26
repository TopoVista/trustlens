# Bounded adaptive evidence retrieval

## Problem and implementation

The one-pass extractor could return "insufficient evidence" because its first six lexical/hash
matches contained discussion rather than direct reports. The controller now freezes one request-local,
owner/workspace-scoped set of at most 500 READY-document chunks, reuses locally hashed vectors,
and ranks an initial six. For supported direct budget, deadline or implementation-status questions
it critiques the original evidence contract, prioritizes missing or unresolved recognized fields,
and also seeks alternative reports. Each of at most three follow-ups ranks twelve passages but admits
at most two new exact original-question field candidates. Distinct values and distinct source
documents take precedence. Initial passages remain in the receipt. The final evidence contract runs
on the original query, not expanded query text. It retains competing reports and unresolved evidence.
The initial and per-search admitted chunk IDs, coverage, stop reason, and candidate count are
included in the unsigned digest-bound receipt. No new provider, credential or dependency is required.

The 1.5s budget checks before starting another follow-up only; it is not a hard request deadline.
The candidate snapshot is read locally from repository results and is not a database transaction or
a proof that documents have not changed after snapshot creation. Scope and query shape are unchanged.
Cross-document comparison stays on its existing conservative contract. Unknowns are not false,
and authority labels are user declarations rather than authenticated truth.

## Primary research influences

- [IRCoT](https://arxiv.org/abs/2212.10509): subsequent retrieval can depend on previous findings.
- [Self-RAG](https://arxiv.org/abs/2310.11511): adapt retrieval and critique instead of assuming
  a fixed first-pass shortlist is sufficient. This implementation uses deterministic checks,
  not the learned reflection-token model, and does not claim Self-RAG benchmark performance.
- [RAGChecker](https://arxiv.org/abs/2408.08067): distinguish retrieval quality from grounded output
  quality. Here the test uses exact original-source spans, recognized-field coverage and
  discrepancies; it is not an executed RAGChecker benchmark.

## Controlled ablation

In the test fixture, the actual SQLite and local-hash retriever reads nine synthetic source
documents: six distractor discussion documents, a direct budget report, a direct deadline report,
and a competing proposed budget report.

| Metric | Initial top-six | Adaptive controller |
| --- | ---: | ---: |
| Recognized field coverage | 0/2 | 2/2 |
| Differing reports surfaced | 0 | 1 |
| Admitted candidates | 6 | 9 |
| Rank searches | 1 | 3 |
| Remote model calls | 0 | 0 |

Final response is PARTIAL, not a decision or truth claim. This is an intentionally constructed
single case demonstrating retrieval behavior; it is not an estimate of production retrieval recall,
general question accuracy, or user efficiency.

Tests cover scope, receipt binding, missing evidence, conflicting values, unsupported query shape,
duplicate candidates, unidentified follow-up candidates, search start time budget, current snapshot
behavior, and unsuccessful documents. Existing API authorization remains unchanged.
