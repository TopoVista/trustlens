"""Portable, unsigned evidence review. Hash detects accidental change, not origin."""
import hashlib
import json

VERSION = "trustlens/evidence-review/2"


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def canonical(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def build_receipt(query, chunks, result, *, scope):
    # Bind every admitted retrieval candidate, not just cited excerpts.
    candidates = [{
        "document_id": c.get("document_id"),
        "chunk_id": c.get("chunk_id"),
        "document_sha256": c.get("document_sha256"),
        "chunk_sha256": sha(c.get("text", "")),
        "authority": c.get("authority_level", "MEDIUM"),
        "authority_basis": "USER_DECLARED",
        "location": c.get("location_info", ""),
    } for c in chunks]
    payload = {
        "format": VERSION, "scope": scope, "query": query,
        "retrieval_scope": "RETRIEVED_CANDIDATES_ONLY",
        "source_candidates": candidates,
        "authority_policy": "Declared labels order reports; they do not authenticate or resolve them.",
        "review_state": "UNREVIEWED",
        "answer": result["answer"], "response_status": result["response_status"],
        "coverage": result["answer_coverage"],
        "coverage_definition": "Fraction of recognized requested fields with eligible source reports; not truth or full semantic question coverage.",
        "verification_mode": result["verification_mode"],
        "claims": result["claims"], "evidence": result["evidence"],
        "discrepancies": result["contradictions"], "unknowns": result["unknowns"],
        "assumptions": result["assumptions"],
    }
    if result.get("retrieval_mode"):
        payload["retrieval_mode"] = result["retrieval_mode"]
    if result.get("adaptive_retrieval") is not None:
        payload["adaptive_retrieval"] = result["adaptive_retrieval"]
    encoded = canonical(payload)
    return {"payload_json": encoded, "sha256": sha(encoded), "signature": None}


def receipt_matches(receipt):
    """Verify payload-byte digest only. No authenticity or decision verification."""
    try:
        data = json.loads(receipt["payload_json"])
        return (data["format"] == VERSION and receipt.get("signature",False) is None
                and canonical(data)==receipt["payload_json"]
                and sha(receipt["payload_json"]) == receipt["sha256"])
    except (KeyError, TypeError, ValueError):
        return False
