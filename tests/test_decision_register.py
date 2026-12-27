from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from fastapi.testclient import TestClient

from app.knowledge import user_storage
from app.knowledge.db import get_db_connection
from app.main import app


def test_human_decision_register(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setattr(user_storage, "USERS_ROOT_DIR", tmp_path / "users")
    user_storage._USER_CONTEXT_CACHE.clear()
    owner, stranger = {"x-user-id": "decision_alice"}, {"x-user-id": "decision_bob"}
    def client():
        return TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50000))
    try:
        with client() as c:
            ws = c.get("/api/workspaces", headers=owner).json()[0]["id"]
            ctx = user_storage.get_user_context("decision_alice")
            source = ctx.repo.add_document(ws, "Synthetic policy", "policy.txt", "txt", "Synthetic launch policy says release after review.")
            requests = f"/api/workspaces/{ws}/evidence-requests"
            decisions = f"/api/workspaces/{ws}/decisions"
            rev = c.get(f"{requests}/sources/{source}/revision", headers=owner).json()["revision"]
            ticket_id = str(uuid4())
            request = dict(id=ticket_id, source_id=source, expected_revision=rev, question="Can we proceed with the release?")
            assert c.post(requests, headers=owner, json=request).status_code == 200
            assert c.get(f"{decisions}/review/{ticket_id}", headers=owner).status_code == 409
            base = dict(id=str(uuid4()), ticket_id=ticket_id, expected_request_version=3, expected_revision=rev,
                        outcome="HOLD", rationale="Await independent assurance.", next_action="Ask release team to verify controls.",
                        responsible_label="Release team", review_date="2027-01-15", confirmed=True)
            assert c.post(decisions, headers=owner, json=base).status_code == 409
            transition = f"{requests}/{ticket_id}/transitions"
            assert c.post(transition, headers=owner, json=dict(operation_id=str(uuid4()), expected_version=1,
                            action="record_reply", reply_summary="Release evidence requires independent assurance.")).status_code == 200
            assert c.post(transition, headers=owner, json=dict(operation_id=str(uuid4()), expected_version=2,
                            action="close_review")).status_code == 200
            review = c.get(f"{decisions}/review/{ticket_id}", headers=owner).json()
            assert review["row_version"] == 3
            assert c.get(decisions, headers=stranger).status_code == 404
            assert c.get(f"{decisions}/review/{ticket_id}", headers=stranger).status_code == 404
            assert c.post(decisions, headers=stranger, json=base).status_code == 404
            assert c.post(decisions, headers=owner, json={**base, "confirmed": False}).status_code == 422
            assert c.post(decisions, headers=owner, json={**base, "expected_revision": "0"*64}).status_code == 409
            assert c.post(decisions, headers=owner, json={**base, "expected_request_version": 2}).status_code == 409
            assert c.post(decisions, headers=owner, json={**base, "outcome": "APPROVED"}).status_code == 422
            assert c.post(decisions, headers=owner, json={**base, "rationale": "too short"}).status_code == 422
            def attempt(_):
                with client() as cc:
                    return cc.post(decisions, headers=owner, json=base)
            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(attempt, range(2)))
            assert all(r.status_code == 200 for r in results)
            assert sorted(r.json()["replayed"] for r in results) == [False, True]
            assert c.post(decisions, headers=owner, json={**base, "rationale": "Altered rationale text."}).status_code == 409
            assert c.post(decisions, headers=owner, json={**base, "id": str(uuid4())}).status_code == 409
            assert c.get(f"{decisions}/review/{ticket_id}", headers=owner).status_code == 409
            record_url = f"{decisions}/{base['id']}"
            assert c.get(record_url, headers=stranger).status_code == 404
            assert c.get(record_url, headers=owner).json()["freshness"] == "current"
            with get_db_connection(ctx.db_path) as db:
                db.execute("UPDATE documents SET raw_content=? WHERE id=?", ("Synthetic source changed.", source))
            assert c.get(record_url, headers=owner).json()["freshness"] == "revisit_required"
            assert c.post(decisions, headers=owner, json={**base, "id": str(uuid4())}).status_code == 409
        user_storage._USER_CONTEXT_CACHE.clear()
        with client() as c:
            data = c.get(decisions, headers=owner).json()
            assert not data["durable"] and len(data["records"]) == 1
            assert data["records"][0]["outcome"] == "HOLD"
            assert c.get(record_url, headers=owner).json()["freshness"] == "revisit_required"
    finally:
        user_storage._USER_CONTEXT_CACHE.clear()
