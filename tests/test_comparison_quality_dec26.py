"""Provider-free comparison acceptance harness with exact evidence offsets."""
import asyncio
import hashlib
import json
import pytest
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / 'backend'
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.planner.planner import AnalysisPlanner
from app.planner.registry import AgentRegistry
from app.knowledge.review_receipt import receipt_matches


class Repo:
    def get_semantic_rules(self, _):
        return []


class Retriever:
    def __init__(self, chunks):
        self.chunks = chunks

    def retrieve(self, *_args, **_kwargs):
        return self.chunks


def chunks():
    return [
        {"document_id": "a", "chunk_id": "a1", "document_title": "QA policy v1", "text": "Synthetic QA policy dated 2026-01-01. The reimbursement limit is $100 per trip. The approval officer is the Finance Manager."},
        {"document_id": "b", "chunk_id": "b1", "document_title": "QA policy v2", "text": "Synthetic QA policy dated 2026-02-01. The reimbursement limit is $150 per trip. The approval officer is the Finance Manager."},
    ]


def run(q, sources):
    planner = object.__new__(AnalysisPlanner)
    planner.repo = Repo()
    planner.retriever = Retriever(sources)
    planner.registry = AgentRegistry()
    return asyncio.run(planner.execute_plan("synthetic", q))


@pytest.mark.parametrize("q", [
    "What is the difference in reimbursement limit between QA policy v1 and QA policy v2?",
    "How does the reimbursement limit differ between QA policy v1 and QA policy v2?",
    "Compare the reimbursement limit in QA policy v1 and QA policy v2",
    "What is the difference between QA policy v1 and QA policy v2?",
    "What changed between QA policy v1 and QA policy v2?",
    "What has changed between QA policy v1 and QA policy v2?",
])
def test_comparison_returns_aligned_reports_with_receipt(q):
    sources = chunks()
    result = run(q, sources)
    assert result["intent"] == "COMPARISON_QUERY"
    pairs = [p for p in result["contradictions"] if p["cause"] == "REPORTED_NUMERIC_DIFFERENCE"]
    money = [p for p in pairs if "$100 per trip" in p["claim_a"] and "$150 per trip" in p["claim_b"]]
    assert len(money) == 1
    assert result["related_knowledge"]["comparisons"] == pairs
    assert result["response_status"] == "PARTIAL"
    assert result["confidence"] == 0
    assert "no completeness" in result["unknowns"][0]
    refs = {r["citation_id"]: r for r in result["evidence"]}
    for pair in pairs:
        assert len(set(pair["citation_ids"])) == 2
        for cid in pair["citation_ids"]:
            ref = refs[cid]
            source = next(c for c in sources if c["chunk_id"] == ref["chunk_id"])
            assert source["text"][ref["span_start"]:ref["span_end"]] == ref["passage"]
            assert hashlib.sha256(source["text"].encode()).hexdigest() == ref["chunk_sha256"]
    assert receipt_matches(result["review_receipt"])
    assert json.loads(result["review_receipt"]["payload_json"])["discrepancies"] == result["contradictions"]


@pytest.mark.parametrize("second", [
    "The reimbursement limit is $150 per month.",
    "The reimbursement limit is EUR 150 per trip.",
    "The reimbursement limit is $150 per trip if approved.",
    "The entertainment limit is $150 per trip.",
])
def test_incomparable_scope_does_not_create_a_paired_difference(second):
    sources = chunks()
    sources[1]["text"] = second
    result = run("Compare reimbursement limit in QA policy v1 and QA policy v2", sources)
    assert not any(p.get("cause") == "REPORTED_NUMERIC_DIFFERENCE" for p in result["contradictions"])


def test_three_document_scope_does_not_silently_pick_pair():
    sources = chunks()
    sources.append({"document_id":"c","chunk_id":"c1","document_title":"QA policy v3","text":"The reimbursement limit is $200 per trip."})
    result=run("Compare reimbursement limit in these policies",sources)
    assert not any(p.get("cause")=="REPORTED_NUMERIC_DIFFERENCE" for p in result["contradictions"])


def test_ambiguity_multiple_values_same_skeleton_not_paired():
    sources=chunks()
    sources[0]["text"]+=" The reimbursement limit is $200 per trip."
    result=run("Compare reimbursement limit in QA policy v1 and QA policy v2",sources)
    assert not any(p.get("cause")=="REPORTED_NUMERIC_DIFFERENCE" for p in result["contradictions"])


def test_explicit_conflict_query_stays_contradiction():
    result=run("Find conflicts in reimbursement limits",chunks())
    assert result["intent"]=="CONTRADICTION_QUERY"


def test_requested_wrong_version_is_not_silently_substituted():
    sources=chunks()
    sources[1]["document_title"]="QA policy v3"
    result=run("What is the difference in reimbursement limit between QA policy v1 and QA policy v2?",sources)
    assert not result["related_knowledge"]["comparisons"]
    assert not any(p.get("cause")=="REPORTED_NUMERIC_DIFFERENCE" for p in result["contradictions"])


@pytest.mark.parametrize("titles", [
    ("Policy v1 and v2", "Policy v3"),
    ("Policy v1", "Policy v1"),
    ("Policy v1/v3", "Policy v2"),
])
def test_requested_versions_require_one_distinct_marker_per_document(titles):
    sources = chunks()
    for source, title in zip(sources, titles):
        source["document_title"] = title
    result = run("Compare reimbursement limit in Policy v1 and Policy v2", sources)
    assert not result["related_knowledge"]["comparisons"]
    assert not any(p.get("cause") == "REPORTED_NUMERIC_DIFFERENCE" for p in result["contradictions"])
    assert receipt_matches(result["review_receipt"])


@pytest.mark.parametrize("query", [
    "Compare travel limit between Policy v1 and Policy v2",
    "Compare travel limit between Travel Policy v1 and Travel Policy v2",
])
@pytest.mark.parametrize("topic,expected", [("meal",False),("travel",True)])
def test_query_topic_must_be_in_both_cited_passages(query, topic, expected):
    sources = chunks()
    for i, source in enumerate(sources):
        source["document_title"] = f"Travel Policy v{i+1}"
        source["text"] = f"The {topic} limit is ${100+50*i} per trip."
    result = run(query, sources)
    pairs = result["related_knowledge"]["comparisons"]
    assert bool(pairs) == expected
    assert receipt_matches(result["review_receipt"])
    for ref in result["evidence"]:
        source = next(c for c in sources if c["chunk_id"] == ref["chunk_id"])
        assert source["text"][ref["span_start"]:ref["span_end"]] == ref["passage"]
        assert hashlib.sha256(source["text"].encode()).hexdigest() == ref["chunk_sha256"]


def test_inconsistent_titles_for_same_document_are_not_a_comparison():
    sources = chunks()
    sources.append({**sources[0], "chunk_id":"a2", "document_title":"QA policy v3"})
    result = run("What changed between QA policy v1 and QA policy v2?", sources)
    assert not result["related_knowledge"]["comparisons"]
