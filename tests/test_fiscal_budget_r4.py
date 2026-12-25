"""Exact alias-scope uncertainty, with actual independent R3 case replay."""
import hashlib
import json
import pytest
from fastapi.testclient import TestClient
from app.knowledge import user_storage
from app.knowledge.answer_evidence import evidence_answer
from app.knowledge.review_receipt import receipt_matches
from app.main import app
from app.models import embeddings, nli
from app.pipeline import generator
from test_fiscal_budget_r3 import QUERY, FULL, CITE, row

TITLE="Official finance record"
BASE="Project Atlas. FY2026 approved budget: USD 95,000."
DIRECT=(TITLE,BASE)
ALIAS=("Atlas cancellation memo","Atlas FY2026 approval was cancelled.")
# The two intentionally conservative abstentions are documented separately:
# arbitrary controller narrative and a literal named prior-FY but untyped
# record, which cannot establish its own exclusive scope.
INDEPENDENT=[
    ("original",[(TITLE,FULL)],1,"EVIDENCE_REPORTED"),
    ("unknown-suffix",[(TITLE,BASE+" The board set aside that authorization.")],0,"INSUFFICIENT_EVIDENCE"),
    ("split",[(TITLE,BASE+"\n\nThe board set aside that authorization.")],0,"INSUFFICIENT_EVIDENCE"),
    ("alias-cancel",[DIRECT,ALIAS],0,"PARTIAL"),
    ("alias-cancel-reversed",[ALIAS,DIRECT],0,"PARTIAL"),
    ("literal-cancel",[DIRECT,(TITLE,"Project Atlas FY2026 approval was cancelled.")],0,"PARTIAL"),
    ("alias-ratify",[DIRECT,(TITLE,"The board did not ratify the FY2026 Atlas budget.")],0,"PARTIAL"),
    ("other-project",[DIRECT,(TITLE,"Project Mercury. FY2026 approved budget: USD 99,000.")],1,"EVIDENCE_REPORTED"),
    ("literal-prior-fy",[DIRECT,(TITLE,"Project Atlas FY2025 approval was cancelled.")],0,"PARTIAL"),
    ("opposite-amount",[DIRECT,(TITLE,"Project Atlas. FY2026 approved budget: USD 97,000.")],0,"PARTIAL"),
    ("no-change",[(TITLE,BASE+" No change in approved budget.")],1,"EVIDENCE_REPORTED"),
    ("untyped-neutral",[(TITLE,BASE+" Finance controller recorded the minute.")],0,"INSUFFICIENT_EVIDENCE"),
]
NEARBY=[
    ("split-no-comma",[(TITLE,BASE.replace("95,000","95000")+"\n\nThe board set aside that authorization.")],0,"INSUFFICIENT_EVIDENCE"),
    ("alias-title",[DIRECT,("Atlas committee record","FY2026 approval was deferred.")],0,"PARTIAL"),
    ("fy-title",[DIRECT,("FY2026 meeting","Atlas budget decision remains unclear.")],0,"PARTIAL"),
    ("concept-title",[DIRECT,("Approval register","Atlas FY2026: committee took a separate action.")],0,"PARTIAL"),
    ("fiscal-year-spelling",[DIRECT,(TITLE,"Atlas fiscal year 2026 budget decision is disputed.")],0,"PARTIAL"),
    ("alias-casefold",[DIRECT,(TITLE,"ATLAS FY2026 approval was deferred.")],0,"PARTIAL"),
    # R6 deliberately no longer infers exclusive scope from untyped year tokens.
    ("alias-other-fy",[DIRECT,(TITLE,"Atlas FY2025 approval was cancelled.")],0,"PARTIAL"),
    ("alias-other-title-fy",[DIRECT,("Atlas FY2025 approval","Deferred.")],0,"PARTIAL"),
    ("r10-no-fy-rescinded",[(TITLE,"Project Atlas. FY2026 approved budget: USD 33000."),(TITLE,"The Atlas approval was rescinded pending board review.")],0,"PARTIAL"),
    ("r10-no-fy-reversed",[(TITLE,"The Atlas approval was rescinded pending board review."),(TITLE,"Project Atlas. FY2026 approved budget: USD 33000.")],0,"PARTIAL"),
    ("r10-no-fy-unrelated",[DIRECT,(TITLE,"Mercury approval was rescinded pending board review.")],1,"EVIDENCE_REPORTED"),
    ("r10-other-fy-rescinded",[DIRECT,(TITLE,"The Atlas FY2025 approval was rescinded pending board review.")],0,"PARTIAL"),
    ("r6-no-fy-active",[DIRECT,(TITLE,"The board rescinded the Atlas approval pending board review.")],0,"PARTIAL"),
    ("r6-unbound-year",[DIRECT,(TITLE,"The Atlas approval was rescinded. FY2025 is the archive folder label.")],0,"PARTIAL"),
    ("r6-title-body",[DIRECT,("Atlas committee record","Approval has been withdrawn pending ratification.")],0,"PARTIAL"),
    ("r6-untyped-neutral-topic",[DIRECT,(TITLE,"Atlas approval appears in the meeting agenda.")],0,"PARTIAL"),
    ("r6-typed-prior-year",[DIRECT,(TITLE,"Project Atlas. FY2025 approved budget: USD 60,000.")],1,"EVIDENCE_REPORTED"),
    ("r6-draft",[DIRECT,(TITLE,"Project Atlas FY2026 proposed budget: USD 99000.")],0,"PARTIAL"),
    ("r6-unrelated-no-fy",[DIRECT,(TITLE,"Mercury approval was revoked.")],1,"EVIDENCE_REPORTED"),
    ("r6-exact-alias-boundary",[DIRECT,(TITLE,"Atlasian approval was revoked.")],1,"EVIDENCE_REPORTED"),
    ("r6-title-body-other-subject",[DIRECT,("Atlas committee record","Mercury approval was withdrawn pending ratification.")],0,"PARTIAL"),
    ("alias-no-fy",[DIRECT,(TITLE,"Atlas approval was cancelled.")],0,"PARTIAL"), # R5 explicit unscoped approval-risk review
    ("alias-no-concept",[DIRECT,(TITLE,"Atlas FY2026 logistics arrangements changed.")],1,"EVIDENCE_REPORTED"),
    ("alias-substring",[DIRECT,(TITLE,"Atlasian FY2026 approval was cancelled.")],1,"EVIDENCE_REPORTED"),
    ("alias-hyphen-boundary",[DIRECT,(TITLE,"Atlas-North FY2026 approval was cancelled.")],1,"EVIDENCE_REPORTED"),
    ("alias-other-project",[DIRECT,("Mercury cancellation memo","Mercury FY2026 approval was cancelled.")],1,"EVIDENCE_REPORTED"),
]


@pytest.mark.parametrize("case,docs,coverage,status", INDEPENDENT+NEARBY, ids=[r[0] for r in INDEPENDENT+NEARBY])
def test_actual_local_api_and_sse(case,docs,coverage,status,tmp_path,monkeypatch):
    monkeypatch.setattr(user_storage,"USERS_ROOT_DIR",tmp_path/"users")
    user_storage._USER_CONTEXT_CACHE.clear()
    monkeypatch.setenv("OPENAI_API_KEY","synthetic-inert-sentinel")
    calls=[]
    def forbid(*_a,**_kw):
        calls.append("provider"); raise AssertionError("Provider call")
    monkeypatch.setattr(embeddings,"OpenAI",forbid)
    monkeypatch.setattr(embeddings.EmbeddingService,"_openai_embed",forbid)
    monkeypatch.setattr(nli,"OpenAI",forbid)
    monkeypatch.setattr(generator,"OpenAI",forbid)
    h={"x-user-id":"fiscal_r4_"+case}
    client=TestClient(app,base_url="http://localhost",client=("127.0.0.1",50000))
    try:
        w=client.get("/api/workspaces",headers=h)
        assert w.status_code==200
        path="/api/workspaces/"+w.json()[0]["id"]
        for title,text in docs:
            ing=client.post(path+"/documents",headers=h,json={"title":title,"raw_content":text,"authority_level":"OFFICIAL"})
            assert ing.status_code==200 and ing.json()["ingestion_status"]=="READY"
        q=client.post(path+"/query-local",headers=h,json={"query":QUERY})
        st=client.post(path+"/query-local/stream",headers=h,json={"query":QUERY})
        assert q.status_code==200 and st.status_code==200
        streamed=json.loads(next(x.split("data: ",1)[1] for x in st.text.split("\n\n") if x.startswith("event: result")))
        for r in (q.json(),streamed):
            assert r["answer_coverage"]==coverage and r["response_status"]==status and r["confidence"]==0, (case,r)
            assert r["retrieval_mode"]=="LOCAL_HASH_V1" and receipt_matches(r["review_receipt"])
            receipt=json.loads(r["review_receipt"]["payload_json"])
            candidates=receipt["source_candidates"]
            assert {c["document_sha256"] for c in candidates}=={hashlib.sha256(t.encode()).hexdigest() for _,t in docs}
            if case=="split-no-comma":
                assert all(c["chunk_sha256"]!=c["document_sha256"] for c in candidates)
            if coverage:
                expected=CITE if case=="original" else BASE
                assert r["evidence"][0]["passage"]==expected
            for ev in r["evidence"]:
                assert any(hashlib.sha256(t.encode()).hexdigest()==ev["chunk_sha256"] and t[ev["span_start"]:ev["span_end"]]==ev["passage"] for _,t in docs)
            if status=="PARTIAL":
                assert all(c["status"]=="UNRESOLVED" for c in r["claims"])
                if case!="opposite-amount":
                    assert not r["contradictions"] and "No prevailing approval" in " ".join(r["unknowns"])
                    assert "REVIEW_REQUIRED" in r["answer"]
                    assert docs[1][1] in {ev["passage"] for ev in r["evidence"]}, (case,r)
                    assert any(c["status"]=="UNRESOLVED" and c["cited_passage"]==docs[1][1] for c in r["claims"])
        assert not calls
    finally:
        user_storage._USER_CONTEXT_CACHE.clear()


def test_exact_multiword_alias_boundaries():
    query=QUERY.replace("Atlas","Atlas North")
    base=BASE.replace("Atlas","Atlas North")
    valid=row(base)
    for text,covered in [
        ("Atlas North FY2026 approval was withheld.",0),
        ("Atlas Northern FY2026 approval was withheld.",1),
        ("Atlas FY2026 approval was withheld.",1),
    ]:
        source=row(text,doc="other",chunk="c2")
        assert evidence_answer(query,[valid,source])["answer_coverage"]==covered
