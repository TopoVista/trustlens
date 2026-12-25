import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.knowledge.answer_evidence import evidence_answer
from app.knowledge.retrieval_expansion import expand_missing_fields
from app.knowledge.review_receipt import build_receipt, receipt_matches

QUESTION = "What is the Atlas delivery deadline? What is the approved budget?"


def chunk(i, text):
    return {"document_id": str(i), "chunk_id": str(i), "document_title": "Atlas memo",
            "text": text, "authority_level": "OFFICIAL"}


def original():
    return [chunk(i, "Atlas delivery deadline is 22 February 2027.") for i in range(6)]


def test_missing_budget_recovers_exact_report_and_receipt():
    rows = original()
    budget = chunk(7, "Atlas approved budget is USD 95,000.")
    assert evidence_answer(QUESTION, rows)["answer_coverage"] == 0.5
    selected, scanned = expand_missing_fields(QUESTION, rows + [budget])
    assert len(selected) == 7 and scanned == 1
    result = evidence_answer(QUESTION, selected)
    assert result["answer_coverage"] == 1
    excerpt = next(e for e in result["evidence"] if e["chunk_id"] == "7")
    assert budget["text"][excerpt["span_start"]:excerpt["span_end"]] == excerpt["passage"]
    assert receipt_matches(build_receipt(QUESTION, selected, result, scope="SYNTHETIC_TEST"))


def test_competing_tail_reports_are_not_cherry_picked():
    rows = original() + [chunk(7, "Atlas approved budget is USD 95,000."),
                        chunk(8, "Atlas approved budget is USD 120,000.")]
    selected, scanned = expand_missing_fields(QUESTION, rows)
    assert len(selected) == 8 and scanned == 2
    result = evidence_answer(QUESTION, selected)
    assert result["response_status"] == "PARTIAL"
    assert result["contradictions"] and result["answer_coverage"] == 0.5


def test_over_budget_and_no_missing_keep_original():
    rows = original()
    extra = [chunk(i, f"Atlas approved budget is USD {i}000.") for i in range(7, 10)]
    assert expand_missing_fields(QUESTION, rows + extra) == (rows, 3)
    assert expand_missing_fields("What is the Atlas delivery deadline?", rows + extra) == (rows, 0)


def test_max_scan_and_character_budget_and_unrelated():
    rows = original()
    unrelated = [chunk(i, "Mercury approved budget is USD 120,000.") for i in range(7, 13)]
    assert expand_missing_fields(QUESTION, rows + unrelated + [chunk(13, "Atlas approved budget is USD 95,000.")]) == (rows, 6)
    assert expand_missing_fields(QUESTION, rows + [chunk(7, "a" * 96001)]) == (rows, 0)
    assert expand_missing_fields("What is the capital of Mars?", rows + unrelated) == (rows, 0)

def test_planner_runs_one_local_ranking_and_receipt_uses_retained_chunks():
    import asyncio
    import json
    from app.planner.planner import AnalysisPlanner
    from app.specialists.synthesis_agent import SynthesisAgent

    class FakeRepo:
        def get_semantic_rules(self, workspace_id):
            return []

    class EmptySpecialist:
        async def analyze(self, workspace_id, context):
            return {"entities": [], "claims": []}

    class FakeRetriever:
        def __init__(self):
            self.calls = []

        def retrieve(self, workspace_id, query, k):
            self.calls.append((workspace_id, query, k))
            return original() + [chunk(7, "Atlas approved budget is USD 95,000.")]

    class FakeRegistry:
        def get(self, name):
            return SynthesisAgent() if name == "synthesis_agent" else EmptySpecialist()

    planner = AnalysisPlanner(FakeRepo())
    planner.retriever = FakeRetriever()
    planner.registry = FakeRegistry()
    result = asyncio.run(planner.execute_plan("local-invented", QUESTION))
    assert planner.retriever.calls == [("local-invented", QUESTION, 12)]
    assert result["answer_coverage"] == 1
    assert "Inspected 1 additional ranked passages" in " ".join(result["plan_trace"])
    receipt = result["review_receipt"]
    assert receipt_matches(receipt)
    payload = json.loads(receipt["payload_json"])
    assert len(payload["source_candidates"]) == 7
    assert payload["source_candidates"][-1]["chunk_id"] == "7"

def test_duplicate_tail_chunk_keeps_one_candidate_and_one_exact_excerpt():
    rows = original()
    budget = chunk(7, "Atlas approved budget is USD 95,000.")
    selected, scanned = expand_missing_fields(QUESTION, rows + [budget, budget])
    assert scanned == 2 and len(selected) == 7
    result = evidence_answer(QUESTION, selected)
    assert len([e for e in result["evidence"] if e["chunk_id"] == "7"]) == 1
