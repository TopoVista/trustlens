"""Bounded, provider-free evidence retrieval with deterministic critique.

The existing answer contract remains authoritative: search expansion is not a
new source of facts. No retrieved text is ever promoted to a search instruction.
"""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Awaitable, Callable
import re
from time import monotonic

from app.knowledge.answer_evidence import (
    FIELD_PATTERNS, UNSUPPORTED_FINANCE, UNSUPPORTED_VALUE_INTENT,
    SUBYEAR_UNSUPPORTED, exact_value_question, evidence_answer,
    requested_fields, source_rows, status_predicates, tokens,
)

MAX_INITIAL = 6
MAX_FOLLOWUPS = 3
MAX_PER_SEARCH = 12
MAX_ADMITTED_PER_SEARCH = 2
MAX_CANDIDATES = MAX_INITIAL + MAX_FOLLOWUPS * MAX_ADMITTED_PER_SEARCH
FOLLOWUP_BUDGET_SECONDS = 1.5
VARIANTS = {
    "budget": "budget approved proposed draft revised authorized",
    "deadline": "deadline delivery date target proposed revised scheduled",
    "implementation": "implemented deployed completed status not confirmed",
}


@dataclass
class RetrievalRun:
    chunks: list[dict[str, Any]]
    audit: dict[str, Any]


def _key(chunk):
    # IDs are persisted workspace-scoped. Older test doubles may not have a
    # chunk ID; preserve their initial snapshots but never admit unidentified
    # follow-up candidates.
    return (chunk.get("document_id"), chunk.get("chunk_id"))


def _supported(query, intent, fields):
    if intent == "COMPARISON_QUERY":
        return "COMPARISON_CONTRACT_UNCHANGED"
    if not fields:
        return "NO_RECOGNIZED_FIELD"
    if (UNSUPPORTED_VALUE_INTENT.search(query) or UNSUPPORTED_FINANCE.search(query)
            or not exact_value_question(query)
            or any(requested_fields(c) and SUBYEAR_UNSUPPORTED.search(c)
                   for c in re.split(r"[?;]", query))
            or len(status_predicates(query)) > 1):
        return "UNSUPPORTED_QUESTION_SHAPE"
    anchors = tokens(query) - {t for t in tokens(query) if any(p.search(t) for p in FIELD_PATTERNS.values())}
    return None if anchors else "SUBJECT_REQUIRED"


def _field_rows(query, chunks, field):
    return [r for r in source_rows(query, chunks) if r["field"] == field]


def _field_gap(report, field, rows):
    return not rows or any(field in text.casefold() for text in report.get("unknowns", []))


async def retrieve_adaptively(retriever, workspace_id: str, query: str, intent: str,
                              on_progress: Callable[[str], Awaitable[None]]) -> RetrievalRun:
    """Initial retrieval, critique, targeted search, recheck; never synthesize
    on modified query text. All searches use exactly the original workspace."""
    started = monotonic()
    # Production uses a single frozen request-local candidate set. Test doubles
    # may implement only retrieve(); retain their compatibility.
    prepare = getattr(retriever, "prepare_snapshot", None)
    rank_snapshot = getattr(retriever, "retrieve_snapshot", None)
    if callable(prepare) and callable(rank_snapshot):
        snapshot = prepare(workspace_id)
        def search(text, k):
            return list(rank_snapshot(snapshot, text, k=k))[:k]
        scope = "REQUEST_LOCAL_CANDIDATE_SNAPSHOT"
    else:
        def search(text, k):
            return list(retriever.retrieve(workspace_id, text, k=k))[:k]
        scope = "RETRIEVER_COMPATIBILITY"
    initial = search(query, MAX_INITIAL)
    fields = requested_fields(query)
    audit = {"mode": "BOUNDED_FIELD_REVIEW_V1", "initial_candidates": len(initial),
             "initial_chunk_ids": [c.get("chunk_id") for c in initial if c.get("chunk_id")],
             "max_searches": 1 + MAX_FOLLOWUPS, "max_candidates": MAX_CANDIDATES,
             "provider_calls": 0, "scope": scope, "followup_start_budget_seconds": FOLLOWUP_BUDGET_SECONDS, "steps": []}
    await on_progress(f"Retrieved {len(initial)} relevant source passage(s).")
    stop = _supported(query, intent, fields)
    if stop:
        return RetrievalRun(initial, {**audit, "searches": 1,
                                      "final_candidates": len(initial), "stop_reason": stop})
    candidates = initial[:]
    baseline = evidence_answer(query, candidates)
    audit["initial_coverage"] = baseline["answer_coverage"]
    audit["initial_discrepancies"] = len(baseline["contradictions"])
    # Determine the order before doing any follow-ups: missing/ambiguous
    # recognized fields first, then counter-report search on covered fields.
    priorities = sorted(fields, key=lambda f: not _field_gap(baseline, f, _field_rows(query, candidates, f)))
    attempted = 0
    budget_exhausted = False
    for field in priorities[:MAX_FOLLOWUPS]:
        if len(candidates) >= MAX_CANDIDATES:
            break
        if monotonic() - started >= FOLLOWUP_BUDGET_SECONDS:
            budget_exhausted = True
            break
        prior_rows = _field_rows(query, candidates, field)
        prior_report = evidence_answer(query, candidates)
        gap = _field_gap(prior_report, field, prior_rows)
        reason = "MISSING_OR_UNRESOLVED_FIELD" if gap else "COUNTER_REPORT_SEARCH"
        # User's query is data, and only a fixed vocabulary is used for expansion.
        # Retain subject and time terms from original query in synthesis; do not
        # treat expansion terms as requested predicates.
        clauses = [c.strip() for c in re.split(r"[?;]", query) if field in requested_fields(c)]
        variant = " ".join(clauses) or query
        variant = (variant[:1600] + " " + VARIANTS[field])[:1800]
        await on_progress(f"Checking {field} with a bounded {'coverage' if gap else 'counter-report'} search.")
        followup = search(variant, MAX_PER_SEARCH)
        attempted += 1
        seen = {_key(c) for c in candidates}
        ranked = []
        prior_values = {r["value"] for r in prior_rows}
        prior_docs = {r["source"]["document_id"] for r in prior_rows}
        # Exact original-query field extraction gates admission (not similarity
        # alone). Rank novel values first and different documents second.
        for rank, c in enumerate(followup):
            key = _key(c)
            if (not all(isinstance(k, str) and k.strip() for k in key) or key in seen):
                continue
            rows = _field_rows(query, [c], field)
            if not rows:
                continue
            novel = any(r["value"] not in prior_values for r in rows)
            independent = c["document_id"] not in prior_docs
            if not novel and not independent:
                continue
            ranked.append((not novel, not independent, rank, c))
        added = 0
        admitted_ids = []
        for _, _, _, chunk in sorted(ranked, key=lambda r: r[:3]):
            if added >= MAX_ADMITTED_PER_SEARCH or len(candidates) >= MAX_CANDIDATES:
                break
            if _key(chunk) not in seen:
                candidates.append(chunk)
                seen.add(_key(chunk))
                added += 1
                admitted_ids.append(chunk["chunk_id"])
        after = evidence_answer(query, candidates)
        audit["steps"].append({"field": field, "reason": reason, "retrieved": len(followup),
                               "admitted": added, "admitted_chunk_ids": admitted_ids, "coverage_before": prior_report["answer_coverage"],
                               "coverage_after": after["answer_coverage"],
                               "discrepancies_after": len(after["contradictions"])})
    final = evidence_answer(query, candidates)
    audit.update(searches=1 + attempted, final_candidates=len(candidates),
                 final_coverage=final["answer_coverage"], final_discrepancies=len(final["contradictions"]),
                 stop_reason=("FOLLOWUP_TIME_BUDGET" if budget_exhausted else
                              "CANDIDATE_LIMIT" if len(candidates) >= MAX_CANDIDATES else
                              "SEARCH_LIMIT" if attempted < len(fields) else
                              "NO_NEW_DISTINCT_REPORTS" if not any(s["admitted"] for s in audit["steps"]) else
                              "FIELD_SEARCHES_COMPLETE"))
    return RetrievalRun(candidates, audit)
