"""Intent dispatch stays selective while preserving structured output."""
import asyncio
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.planner.planner import AnalysisPlanner


class _Repo:
    def get_semantic_rules(self, _workspace):
        return []


class _Retriever:
    def retrieve(self, *_args, **_kwargs):
        return [
            {"text": "Revenue was 10 percent.", "document_id": "doc-a", "document_title": "A", "location_info": "Section 1"},
            {"text": "Revenue was 20 percent.", "document_id": "doc-b", "document_title": "B", "location_info": "Section 1"},
        ]


class _Specialist:
    def __init__(self, name, contexts):
        self.name = name
        self.contexts = contexts

    async def analyze(self, _workspace, context):
        self.contexts[self.name] = context
        values = {
            "entity_agent": {"entities": []},
            "comparison_agent": {"differences": [{"what_changed": "10 to 20"}]},
            "synthesis_agent": {
                "answer": "Comparison complete.", "confidence": 1.0,
                "claims": [], "evidence": [], "contradictions": [],
                "assumptions": [], "unknowns": [], "related_knowledge": {},
            },
        }
        if self.name in {"claim_detective", "evidence_agent"}:
            raise AssertionError(f"{self.name} should not run for comparisons")
        return values.get(self.name, {})


class _Registry:
    def __init__(self):
        self.calls = []
        self.contexts = {}

    def get(self, name):
        self.calls.append(name)
        return _Specialist(name, self.contexts)


def test_comparison_intent_skips_claim_evidence_pipeline():
    planner = object.__new__(AnalysisPlanner)
    planner.repo = _Repo()
    planner.retriever = _Retriever()
    planner.registry = _Registry()

    result = asyncio.run(planner.execute_plan("ws", "Compare the two reports"))

    assert result["intent"] == "COMPARISON_QUERY"
    assert result["related_knowledge"]["comparisons"]
    assert "comparison_agent" in planner.registry.calls
    assert "claim_detective" not in planner.registry.calls
    assert "evidence_agent" not in planner.registry.calls
    assert planner.registry.contexts["synthesis_agent"]["comparisons"]


def test_planner_reports_real_stage_updates_to_callback():
    planner = object.__new__(AnalysisPlanner)
    planner.repo = _Repo()
    planner.retriever = _Retriever()
    planner.registry = _Registry()
    updates = []

    async def report(message):
        updates.append(message)

    asyncio.run(planner.execute_plan("ws", "Compare the two reports", on_progress=report))

    assert updates[0] == "Classified the question and selected the relevant verification path."
    assert "Searching the workspace for relevant source passages." in updates
    assert any("Comparing the most relevant source passages." == update for update in updates)
    assert updates[-1] == "Packaging the answer contract and linked evidence for review."


def _planner_for_chunks(chunks):
    planner = object.__new__(AnalysisPlanner)
    planner.repo = _Repo()
    planner.retriever = _Retriever()
    planner.retriever.retrieve = lambda *_args, **_kwargs: chunks
    planner.registry = _Registry()
    return planner


def test_difference_between_routes_to_comparison():
    planner = _planner_for_chunks([])
    assert planner.classify_intent("What is the difference between report A and report B?") == "COMPARISON_QUERY"


def test_comparison_uses_distinct_document_ids_not_adjacent_passages():
    chunks = [
        {"document_id": "a", "document_title": "Same title", "text": "Relevant passage from A."},
        {"document_id": "a", "document_title": "Same title", "text": "Another passage from A."},
        {"document_id": "b", "document_title": "Same title", "text": "Relevant passage from B."},
    ]
    planner = _planner_for_chunks(chunks)
    asyncio.run(planner.execute_plan("ws", "Compare the reports"))
    context = planner.registry.contexts["comparison_agent"]
    assert context["doc_a_text"] == chunks[0]["text"]
    assert context["doc_b_text"] == chunks[2]["text"]


def test_comparison_abstains_when_no_second_document_was_retrieved():
    chunks = [
        {"document_id": "a", "document_title": "A", "text": "Passage one."},
        {"document_id": "a", "document_title": "A", "text": "Passage two."},
        {"document_title": "Unidentified", "text": "Unidentified source."},
    ]
    planner = _planner_for_chunks(chunks)
    result = asyncio.run(planner.execute_plan("ws", "Compare the reports"))
    assert "comparison_agent" not in planner.registry.calls
    assert not result["related_knowledge"].get("comparisons")
    assert any("distinct documents" in note for note in result["unknowns"])


def test_comparison_excerpt_fallback_has_two_document_sources():
    from app.knowledge.answer_evidence import evidence_answer
    chunks = [
        {"document_id": "a", "chunk_id": "a1", "document_title": "A", "text": "The report mentions revenue of 10 percent. The report mentions delivery next week."},
        {"document_id": "a", "chunk_id": "a2", "document_title": "A", "text": "Another source passage with revenue of 11 percent."},
        {"document_id": "b", "chunk_id": "b1", "document_title": "B", "text": "The report mentions revenue of 20 percent."},
    ]
    result = evidence_answer("Compare both reports", chunks, comparisons=[{"what_changed": "candidate"}])
    assert {row["document_id"] for row in result["evidence"]} == {"a", "b"}
    assert result["response_status"] == "PARTIAL"


def test_single_document_comparison_preserves_receipt_and_explicit_uncertainty():
    import json
    from app.knowledge.review_receipt import receipt_matches
    from app.planner.registry import AgentRegistry
    chunks = [
        {"document_id": "a", "chunk_id": "a1", "document_title": "A",
         "text": "The Atlas report records a revenue of 10 percent."},
        {"document_id": "a", "chunk_id": "a2", "document_title": "A",
         "text": "The Atlas report records a revenue of 20 percent."},
    ]
    planner = _planner_for_chunks(chunks)
    planner.registry = AgentRegistry()
    result = asyncio.run(planner.execute_plan("ws", "Compare both reports"))
    assert not result["related_knowledge"]["comparisons"]
    assert result["response_status"] in {"PARTIAL", "INSUFFICIENT_EVIDENCE"}
    assert any("distinct documents" in note for note in result["unknowns"])
    assert receipt_matches(result["review_receipt"])
    assert json.loads(result["review_receipt"]["payload_json"])["unknowns"] == result["unknowns"]
