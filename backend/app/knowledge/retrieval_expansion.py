"""Bounded evidence-field recovery over an already ranked local candidate list."""
from app.knowledge.answer_evidence import evidence_answer, requested_fields, source_rows

BASE_LIMIT = 6
SCAN_LIMIT = 6
ADD_LIMIT = 2
TAIL_CHAR_LIMIT = 96000


def expand_missing_fields(query: str, ranked: list[dict]) -> tuple[list[dict], int]:
    """Keep the initial ranking; add all relevant tail chunks only within budget.

    Expansion never changes the question, the extractor or qualification rules.
    If too many additional reports match, keep the original abstention rather
    than choosing a conveniently favorable subset of the scanned reports.
    """
    primary = ranked[:BASE_LIMIT]
    tail = ranked[BASE_LIMIT:BASE_LIMIT + SCAN_LIMIT]
    fields = requested_fields(query)
    if not fields or not tail:
        return primary, 0
    initial = evidence_answer(query, primary)
    unknowns = set(initial["unknowns"])
    missing = {
        field for field in fields
        if f"No direct workspace evidence for {field if field != 'implementation' else 'implementation status'}." in unknowns
    }
    if not missing or sum(len(c.get("text", "")) for c in tail) > TAIL_CHAR_LIMIT:
        return primary, 0
    matched_ids = {
        (row["source"]["document_id"], row["source"]["chunk_id"])
        for row in source_rows(query, tail) if row["field"] in missing
    }
    additions = []
    seen = {(c.get("document_id"), c.get("chunk_id")) for c in primary}
    for candidate in tail:
        key = (candidate.get("document_id"), candidate.get("chunk_id"))
        if key in matched_ids and key not in seen:
            additions.append(candidate)
            seen.add(key)
    if len(additions) > ADD_LIMIT:
        return primary, len(tail)
    return primary + additions, len(tail)
