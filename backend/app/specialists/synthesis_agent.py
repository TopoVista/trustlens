"""Question-scoped source evidence synthesis.

The current safe mode returns exact reported evidence and coverage, not a
free-form generated answer. A future provider-backed synthesis must be
independently verified before it can replace this contract.
"""
from typing import Any, Dict
from app.specialists.base import BaseSpecialist
from app.knowledge.answer_evidence import evidence_answer


class SynthesisAgent(BaseSpecialist):
    def __init__(self):
        super().__init__(
            name="Synthesis Specialist",
            description="Presents relevant source reports, exact citation spans and unresolved fields",
            capabilities=["evidence_excerpts","uncertainty_preservation","answer_contract"],
        )

    async def analyze(self, workspace_id: str, context: Dict[str, Any]) -> Dict[str, Any]:
        result = evidence_answer(context.get("query",""), context.get("retrieved_chunks",[]),
                                 comparisons=context.get("comparisons",[]),
                                 comparison_requested=context.get("intent")=="COMPARISON_QUERY")
        result["related_knowledge"] = {
            "entities":[e.get("name") for e in context.get("entities",[])[:6]],
            "events":[e.get("title") for e in context.get("events",[])[:4]],
            "comparisons":context.get("comparisons",[])[:4],
            "patterns":context.get("patterns",[])[:4],
            "answer_kind":"source_report",
        }
        return result
