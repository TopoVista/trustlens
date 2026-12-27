"""Synthetic additive migration and old-client read contract acceptance."""
from uuid import uuid4

from app.knowledge.db import ensure_schema, get_db_connection
from app.knowledge.decision_register import DecisionRegister
from app.knowledge.evidence_requests import EvidenceRequests
from app.knowledge.hybrid_retriever import HybridKnowledgeRetriever
from app.knowledge.repository import KnowledgeRepository


def test_legacy_store_preserved_across_additive_decision_schema(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    path = str(tmp_path / "existing.db")
    ensure_schema(path)
    repo = KnowledgeRepository(path)
    workspace = repo.create_workspace("Existing fixture", owner_user_id="alice")["id"]
    doc = repo.add_document(workspace, "Existing source", "fixture.txt", "text", "Atlas budget is USD 80000.")
    repo.add_chunks([dict(id="c", workspace_id=workspace, document_id=doc, chunk_index=0, text="Atlas budget is USD 80000.")])
    requests = EvidenceRequests(path)
    digest = requests.revision(workspace, "alice", doc)["revision"]
    ticket = str(uuid4())
    requests.create(workspace, "alice", ticket, doc, digest, "Review reported budget.", "Finance", "")
    requests.transition(workspace, "alice", ticket, str(uuid4()), 1, "record_reply", "Unverified budget clarification.")
    requests.transition(workspace, "alice", ticket, str(uuid4()), 2, "close_review", "")
    before = requests.inspect(workspace, "alice", ticket)
    original = repo.get_document(workspace, doc)
    # The fixture models a pre-upgrade database by removing only its empty,
    # newly introduced table. No production/database URLs are involved.
    with get_db_connection(path) as conn:
        conn.execute("DROP TABLE decision_records")
    ensure_schema(path)
    assert repo.get_document(workspace, doc) == original
    assert requests.inspect(workspace, "alice", ticket) == before
    assert requests.list(workspace, "alice")[0]["id"] == ticket
    assert HybridKnowledgeRetriever(repo).retrieve(workspace, "What is Atlas budget?", 6)[0]["chunk_id"] == "c"
    register = DecisionRegister(path)
    result = register.create_decision(workspace, "alice", str(uuid4()), ticket, 3, digest, "HOLD",
                                      "Wait for another review.", "Obtain independent evidence.", "Finance", "2027-01-15")
    ensure_schema(path)
    assert register.inspect_decision(workspace, "alice", result["id"])["freshness"] == "current"
    assert requests.inspect(workspace, "alice", ticket) == before
