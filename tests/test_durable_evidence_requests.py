"""Synthetic, isolated private evidence handoff and durable state checks."""
import json
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from fastapi.testclient import TestClient
from app.main import app
from app.knowledge import user_storage
from app.knowledge.db import get_db_connection
from app.knowledge.evidence_requests import EvidenceRequests

def test_request_reopens_and_versioned_reply_is_idempotent(tmp_path,monkeypatch):
    monkeypatch.delenv("DATABASE_URL",raising=False)
    monkeypatch.setattr(user_storage,"USERS_ROOT_DIR",tmp_path/"users")
    user_storage._USER_CONTEXT_CACHE.clear()
    headers={"x-user-id":"durable_alice"}
    other={"x-user-id":"durable_bob"}
    def new_client():
        return TestClient(app,base_url="http://localhost",client=("127.0.0.1",50000))
    with new_client() as client:
        ws=client.get("/api/workspaces",headers=headers).json()[0]["id"]
        ctx=user_storage.get_user_context("durable_alice")
        path=ctx.db_path
        source=ctx.repo.add_document(ws,"Test policy","policy.txt","txt","Synthetic policy says retention 30 days.")
        url=f"/api/workspaces/{ws}/evidence-requests"
        rev=client.get(f"{url}/sources/{source}/revision",headers=headers).json()["revision"]
        new={"id":str(uuid4()),"source_id":source,"expected_revision":rev,"question":"What retention exception applies?","owner_label":"Operations team","due_date":"2027-01-05"}
        response=client.post(url,headers=headers,json=new)
        assert response.status_code==200,response.text
        ticket=response.json(); assert ticket["state"]=="OPEN" and not ticket["replayed"]
        assert "Synthetic policy" not in json.dumps(ticket)
        created=client.post(url,headers=headers,json=new).json();assert created["replayed"]
        assert client.post(url,headers=headers,json={**new,"question":"Changed question?"}).status_code==409
        assert client.get(url,headers=other).status_code==404
        assert client.get(f"{url}/{new['id']}",headers=other).status_code==404
        assert client.get(f"{url}/sources/{source}/revision",headers=other).status_code==404
    # Recreate context and client, not just a React remount.
    user_storage._USER_CONTEXT_CACHE.clear()
    with new_client() as client:
        data=client.get(url,headers=headers).json();assert data["storage_backend"]=="sqlite" and not data["durable"]
        assert data["requests"][0]["id"]==new["id"]
        ticket_url=f"{url}/{new['id']}"
        assert client.get(ticket_url,headers=headers).json()["freshness"]=="current"
        transition={"operation_id":str(uuid4()),"expected_version":1,"action":"record_reply","reply_summary":"Operations provided an unverified exception summary."}
        assert client.post(ticket_url+"/transitions",headers=other,json=transition).status_code==404
        # Two callers with same operation ID: only one version increment.
        repo=EvidenceRequests(path)
        def record():
            return repo.transition(ws,"durable_alice",new["id"],transition["operation_id"],1,"record_reply",transition["reply_summary"])
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:record(),range(2)))
        assert sorted(x["replayed"] for x in results)==[False,True]
        assert all(x["row_version"]==2 and x["state"]=="REPLY_RECORDED" for x in results)
        bad=client.post(ticket_url+"/transitions",headers=headers,json={**transition,"reply_summary":"Different reply."});assert bad.status_code==409
        stale=client.post(ticket_url+"/transitions",headers=headers,json={"operation_id":str(uuid4()),"expected_version":1,"action":"close_review"});assert stale.status_code==409
        # Update underlying source under same ID: stale reference is rejected.
        conn=get_db_connection(path)
        with conn: conn.execute("UPDATE documents SET raw_content=? WHERE id=?",("Synthetic policy now says 90 days.",source))
        conn.close()
        assert client.get(ticket_url,headers=headers).json()["freshness"]=="stale"
        final=client.post(ticket_url+"/transitions",headers=headers,json={"operation_id":str(uuid4()),"expected_version":2,"action":"close_review"});assert final.status_code==409
        assert client.post(url,headers=headers,json={**new,"id":str(uuid4())}).status_code==409
        # Current source can support an explicit *new* reviewed request.
        rev2=client.get(f"{url}/sources/{source}/revision",headers=headers).json()["revision"]
        assert rev2!=rev
        fresh_id=str(uuid4())
        fresh=client.post(url,headers=headers,json={**new,"id":fresh_id,"expected_revision":rev2})
        assert fresh.status_code==200
        fresh_url=f"{url}/{fresh_id}/transitions"
        assert client.post(fresh_url,headers=headers,json={**transition,"operation_id":str(uuid4())}).status_code==200
        done=client.post(fresh_url,headers=headers,json={"operation_id":str(uuid4()),"expected_version":2,"action":"close_review"})
        assert done.status_code==200 and done.json()["state"]=="CLOSED_REVIEWED"
        # Separate synthetic owner can create own workspace but cannot read this one.
        other_ws=client.get("/api/workspaces",headers=other).json()[0]["id"]
        assert other_ws!=ws
        assert client.get(f"/api/workspaces/{other_ws}/evidence-requests/{fresh_id}",headers=other).status_code==404
        # Delete current source: request remains as a record, no claim of verification.
        conn=get_db_connection(path)
        with conn: conn.execute("DELETE FROM documents WHERE id=?",(source,))
        conn.close()
        assert client.get(f"{url}/{fresh_id}",headers=headers).json()["freshness"]=="source_unavailable"
        assert len(client.get(url,headers=headers).json()["requests"])==2
    user_storage._USER_CONTEXT_CACHE.clear()
