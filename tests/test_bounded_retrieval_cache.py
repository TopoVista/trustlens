"""Synthetic free-tier retrieval resource regression."""
import hashlib

from app.knowledge.db import ensure_schema, get_db_connection
from app.knowledge.hybrid_retriever import HybridKnowledgeRetriever, LOCAL_RETRIEVAL_MODE
from app.knowledge.repository import KnowledgeRepository


def test_snapshot_filters_before_bound_and_reads_only_candidate_vectors(tmp_path, monkeypatch):
    path = str(tmp_path / "retrieval.db")
    ensure_schema(path)
    repo = KnowledgeRepository(path)
    ws = repo.create_workspace("fixture", owner_user_id="alice")["id"]
    foreign = repo.create_workspace("fixture", owner_user_id="bob")["id"]
    def source(workspace, title, text, status="READY"):
        return repo.add_document(workspace, title, title + ".txt", "text", text,
                                 content_hash=hashlib.sha256(text.encode()).hexdigest(),
                                 ingestion_status=status)
    ready = source(ws, "Ready report", "Atlas budget is USD 10000.")
    failed = source(ws, "Incomplete import", "Synthetic failure evidence", "FAILED")
    another = source(foreign, "Other workspace", "Atlas budget is USD 99999.")
    repo.add_chunks([dict(id="ready", workspace_id=ws, document_id=ready, chunk_index=0, text="Atlas budget is USD 10000.")])
    repo.add_chunks([dict(id=f"failed-{i:03}", workspace_id=ws, document_id=failed, chunk_index=i, text="Incomplete") for i in range(501)])
    repo.add_chunks([dict(id="foreign", workspace_id=foreign, document_id=another, chunk_index=0, text="Atlas budget is USD 99999.")])
    with get_db_connection(path) as conn:
        conn.execute("UPDATE chunks SET created_at='2027-01-01' WHERE document_id=?", (failed,))
    # Malformed candidate cache must be repaired, while noncandidate and foreign
    # blobs are not read by the request.
    repo.set_chunk_embedding(ws, "ready", b"bad", 512, LOCAL_RETRIEVAL_MODE)
    repo.set_chunk_embedding(ws, "failed-000", b"bad", 512, LOCAL_RETRIEVAL_MODE)
    repo.set_chunk_embedding(foreign, "foreign", b"bad", 512, LOCAL_RETRIEVAL_MODE)
    calls = []
    orig = repo.get_chunk_embeddings
    def selected(workspace, ids=None):
        calls.append((workspace, ids))
        return orig(workspace, ids)
    monkeypatch.setattr(repo, "get_chunk_embeddings", selected)
    def forbid(*_args, **_kwargs):
        raise AssertionError("Retrieval must not load whole source bodies or unbounded chunk sets")
    monkeypatch.setattr(repo, "get_documents", forbid)
    monkeypatch.setattr(repo, "get_chunks", forbid)
    r = HybridKnowledgeRetriever(repo)
    snapshot = r.prepare_snapshot(ws)
    results = r.retrieve_snapshot(snapshot, "Atlas budget?", 6)
    assert calls == [(ws, ["ready"])]
    assert [row["chunk_id"] for row in results] == ["ready"]
    assert results[0]["document_title"] == "Ready report"
    assert results[0]["document_sha256"] == hashlib.sha256(b"Atlas budget is USD 10000.").hexdigest()
    repaired = orig(ws, ["ready"])["ready"]
    assert repaired[0].shape == (512,) and repaired[1] == LOCAL_RETRIEVAL_MODE
    assert orig(ws, ["foreign"]) == {}
    assert orig(ws, ["failed-000"]) == {}


def test_candidate_projection_is_deterministically_bounded(tmp_path):
    path = str(tmp_path / "bounded.db")
    ensure_schema(path)
    repo = KnowledgeRepository(path)
    ws = repo.create_workspace("fixture", owner_user_id="alice")["id"]
    doc = repo.add_document(ws, "Large synthetic document", "fixture.txt", "text", "Not returned by the candidate query.")
    repo.add_chunks([dict(id=f"candidate-{i:03}", workspace_id=ws, document_id=doc, chunk_index=i, text="Synthetic passage") for i in range(501)])
    with get_db_connection(path) as conn:
        conn.execute("UPDATE chunks SET created_at='2027-01-01' WHERE document_id=?", (doc,))
    rows = repo.get_retrieval_candidates(ws)
    assert len(rows) == 500
    assert [row["id"] for row in rows] == [f"candidate-{i:03}" for i in range(500)]
    assert all("raw_content" not in row and row["document_title"] == "Large synthetic document" for row in rows)
