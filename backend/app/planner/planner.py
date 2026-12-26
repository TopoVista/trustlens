"""Intent-Aware Analysis Planner for TrustLens Knowledge Intelligence"""
import re
import time
import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional
from app.planner.registry import AgentRegistry
from app.knowledge.repository import KnowledgeRepository
from app.knowledge.hybrid_retriever import HybridKnowledgeRetriever, LOCAL_RETRIEVAL_MODE
from app.knowledge.adaptive_retrieval import retrieve_adaptively

logger = logging.getLogger("trustlens.planner")


class AnalysisPlanner:
    """
    Decomposes user questions into a targeted task graph of specialized capabilities.
    Does NOT invoke every agent for every query.
    Generates a transparent analysis trace showing exactly what the system investigated.
    """

    def __init__(self, repo: Optional[KnowledgeRepository] = None):
        self.repo = repo or KnowledgeRepository()
        self.retriever = HybridKnowledgeRetriever(self.repo)
        self.registry = AgentRegistry()

    def classify_intent(self, query: str) -> str:
        q = query.lower()
        if q.startswith("why") or "reason" in q or "cause" in q or "why did" in q:
            return "WHY_ANALYSIS"
        elif re.search(r"\bwhat\s+(?:has\s+)?changed\s+between\b|\bdifferences?\s+(?:between\b|(?:in|of)\b[^?.;]{0,160}\bbetween\b)|\bdiffer(?:s|ed)?\b[^?.;]{0,120}\bbetween\b", q):
            return "COMPARISON_QUERY"
        elif "contradict" in q or "conflict" in q or "disagree" in q:
            return "CONTRADICTION_QUERY"
        elif "missing" in q or "gap" in q or "don't know" in q or "blind spot" in q or "unknown" in q:
            return "GAP_QUERY"
        elif "compare" in q or "versus" in q or " vs " in q:
            return "COMPARISON_QUERY"
        elif "differ" in q:
            return "CONTRADICTION_QUERY"
        elif "pattern" in q or "trend" in q or "anomaly" in q or "what should i know" in q:
            return "DISCOVERY_QUERY"
        else:
            return "FACTUAL_QUERY"

    async def execute_plan(
        self,
        workspace_id: str,
        query: str,
        on_progress: Optional[Callable[[str], Awaitable[None]]] = None,
    ) -> Dict[str, Any]:
        """Run an analysis plan and optionally report its completed live stages."""
        async def report(message: str) -> None:
            if on_progress is not None:
                await on_progress(message)

        start_time = time.perf_counter()
        intent = self.classify_intent(query)
        logger.info("Executing plan for workspace '%s', intent: %s", workspace_id, intent)
        await report("Classified the question and selected the relevant verification path.")

        plan_trace: List[str] = []

        # 1. Base Retrieval
        await report("Searching the workspace for relevant source passages.")
        retrieval_run = await retrieve_adaptively(self.retriever, workspace_id, query, intent, report)
        retrieved_chunks = retrieval_run.chunks
        retrieval_audit = retrieval_run.audit
        plan_trace.append(f"Retrieved {retrieval_audit['initial_candidates']} initial source passages via local feature-hash and keyword search (no remote model)")
        for step in retrieval_audit["steps"]:
            plan_trace.append(f"{step['field']}: {step['reason']}; admitted {step['admitted']} distinct source passages")
        plan_trace.append(f"Adaptive evidence retrieval stopped: {retrieval_audit['stop_reason']} ({retrieval_audit['searches']} searches; {len(retrieved_chunks)} candidates)")

        ent_context = " ".join([c["text"] for c in retrieved_chunks])
        semantic_rules = self.repo.get_semantic_rules(workspace_id)
        entities: List[Dict[str, Any]] = []
        claims: List[Dict[str, Any]] = []
        verified_claims: List[Dict[str, Any]] = []

        # 2. Select the smallest useful specialist set. Comparison requests
        # operate on retrieved documents directly; they do not need every
        # extraction and verification specialist to run first.
        if intent in {"WHY_ANALYSIS", "FACTUAL_QUERY", "DISCOVERY_QUERY", "COMPARISON_QUERY"}:
            await report("Extracting contextual entities from the retrieved passages.")
            entity_agent = self.registry.get("entity_agent")
            ent_res = await entity_agent.analyze(
                workspace_id, {"text": ent_context, "semantic_rules": semantic_rules}
            )
            entities = ent_res.get("entities", [])
            if entities:
                plan_trace.append(
                    f"Identified {len(entities)} contextual entities ({', '.join([e['name'] for e in entities[:3]])})"
                )
            await report(f"Finished contextual entity review: {len(entities)} found.")

        if intent != "COMPARISON_QUERY":
            await report("Extracting atomic assertions for evidence review.")
            claim_detective = self.registry.get("claim_detective")
            claims = []
            for chunk in retrieved_chunks:
                claim_res = await claim_detective.analyze(workspace_id, {
                    "text": chunk.get("text",""), "document_id": chunk.get("document_id")
                })
                for claim in claim_res.get("claims",[]):
                    claims.append({**claim,"document_title":chunk.get("document_title"),
                                   "source_chunk_id":chunk.get("chunk_id")})
            plan_trace.append(f"Extracted {len(claims)} atomic assertions")

            # Source-assertion extraction is useful context, but verifying all
            # retrieved claims is not a question-level answer evaluation.
            # The extractive contract selects exact relevant spans instead.
            verified_claims = claims
            await report("Prepared source assertions for exact passage review.")

        # 3. Intent-specific specialist dispatch
        contradictions = []
        knowledge_gaps = []
        events = []
        comparisons = []
        patterns = []

        if intent == "WHY_ANALYSIS":
            await report("Constructing a timeline from the retrieved passages.")
            timeline_agent = self.registry.get("timeline_agent")
            time_res = await timeline_agent.analyze(workspace_id, {"text": ent_context})
            events = time_res.get("events", [])
            if events:
                plan_trace.append(f"Constructed chronological timeline ({len(events)} temporal anchors)")
            await report(f"Completed timeline review with {len(events)} temporal anchor(s).")

        comparison_unavailable = False
        if intent == "COMPARISON_QUERY":
            # Retrieval ranks passages, not documents. Never mistake two chunks
            # from one source (or an unidentified source) for two documents.
            candidates = {}
            for chunk in retrieved_chunks:
                document_id = chunk.get("document_id")
                if isinstance(document_id, str) and document_id.strip() and chunk.get("text", "").strip():
                    candidates.setdefault(document_id, chunk)
                if len(candidates) == 2:
                    break
            if len(candidates) < 2:
                comparison_unavailable = True
                message = "Comparison requires retrieved passages from at least two distinct documents."
                plan_trace.append(message)
                await report(message)
            else:
                await report("Comparing the most relevant source passages.")
                comparison_agent = self.registry.get("comparison_agent")
                first, second = candidates.values()
                comparison_res = await comparison_agent.analyze(workspace_id, {
                    "doc_a_text": first.get("text", ""),
                    "doc_b_text": second.get("text", ""),
                    "doc_a_title": first.get("document_title", "Source A"),
                    "doc_b_title": second.get("document_title", "Source B"),
                })
                comparisons = comparison_res.get("differences", [])
                plan_trace.append(f"Compared two retrieved documents; found {len(comparisons)} candidate differences")
                await report(f"Completed passage comparison with {len(comparisons)} candidate difference(s).")

        if intent == "DISCOVERY_QUERY":
            await report("Scanning the retrieved sources for cross-document patterns.")
            pattern_agent = self.registry.get("pattern_hunter")
            pattern_res = await pattern_agent.analyze(
                workspace_id, {"chunks": retrieved_chunks, "claims": claims}
            )
            patterns = pattern_res.get("patterns", [])
            plan_trace.append(f"Scanned {len(patterns)} cross-document patterns")
            await report(f"Completed pattern scan with {len(patterns)} signal(s).")

        # 5. Synthesis following Phase 11 Answer Contract
        synthesis_agent = self.registry.get("synthesis_agent")
        plan_trace.append("Selecting exact source passages and question coverage; retaining competing reports")
        await report("Synthesizing the answer while preserving evidence and uncertainty.")

        synthesis_res = await synthesis_agent.analyze(workspace_id, {
            "query": query,
            "intent": intent,
            "retrieved_chunks": retrieved_chunks,
            "verified_claims": verified_claims,
            "contradictions": contradictions,
            "knowledge_gaps": knowledge_gaps,
            "entities": entities,
            "events": events,
            "comparisons": comparisons,
            "patterns": patterns,
            "semantic_rules": semantic_rules
        })

        if comparison_unavailable:
            unknown = "Comparison requires retrieved passages from at least two distinct documents."
            synthesis_res["unknowns"] = [*synthesis_res["unknowns"], unknown]
            synthesis_res["answer"] += "\nUnresolved: " + unknown
            if synthesis_res.get("response_status") == "EVIDENCE_REPORTED":
                synthesis_res["response_status"] = "PARTIAL"

        total_ms = round((time.perf_counter() - start_time) * 1000, 1)
        await report("Packaging the answer contract and linked evidence for review.")

        related_knowledge = dict(synthesis_res["related_knowledge"])
        if intent == "COMPARISON_QUERY" and synthesis_res.get("verification_mode") == "EXTRACTIVE_REPORT":
            # The unvalidated specialist output is only planning context. The
            # published comparison metadata must have the same exact excerpt
            # references as the evidence contract and receipt.
            related_knowledge["comparisons"] = [p for p in synthesis_res["contradictions"] if p.get("cause") == "REPORTED_NUMERIC_DIFFERENCE"]
        elif comparisons:
            related_knowledge["comparisons"] = comparisons
        if patterns:
            related_knowledge["patterns"] = patterns

        from app.knowledge.review_receipt import build_receipt
        synthesis_res["retrieval_mode"] = LOCAL_RETRIEVAL_MODE
        synthesis_res["adaptive_retrieval"] = retrieval_audit
        return {
            "retrieval_mode": LOCAL_RETRIEVAL_MODE,
            "adaptive_retrieval": retrieval_audit,
            "review_receipt": build_receipt(query,retrieved_chunks,synthesis_res,scope="PRIVATE_WORKSPACE") if synthesis_res.get("verification_mode")=="EXTRACTIVE_REPORT" else None,
            "query": query,
            "intent": intent,
            "answer": synthesis_res["answer"],
            "confidence": synthesis_res["confidence"],
            "claims": synthesis_res["claims"],
            "evidence": synthesis_res["evidence"],
            "contradictions": synthesis_res["contradictions"],
            "assumptions": synthesis_res["assumptions"],
            "unknowns": synthesis_res["unknowns"],
            "related_knowledge": related_knowledge,
            "plan_trace": plan_trace,
            "latency_ms": total_ms,
            **{key:synthesis_res[key] for key in ("response_status","answer_coverage","verification_mode") if key in synthesis_res}
        }
