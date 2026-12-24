"""Disclosed independent R1 holdouts + receipt acceptance. Synthetic only."""
import json
import hashlib
import pytest
from test_answer_evidence_r1 import fixture,seed
from app.knowledge.answer_evidence import evidence_answer
from app.knowledge.review_receipt import receipt_matches,build_receipt

def row(text,id="A",authority="OFFICIAL"):
    return {"document_id":id,"chunk_id":id+"1","document_title":id,"authority_level":authority,"text":text}

@pytest.mark.parametrize("q,doc",[
    ("What is Orion approved budget?","Orion approved budget is not USD 50000."),
    ("What is Orion approved budget?","Orion approved budget is USD 50000 if the board consents."),
    ("What is Orion approved 2027 budget?","Orion approved 2026 budget is USD 50000. Orion 2027 budget is unavailable."),
    ("What is Orion Canada approved budget?","Orion US approved budget is USD 50000. Orion Canada budget is unavailable."),
    ("What is Atlas approved budget?","Atlas and Mercury approved budget is USD 50000."),
    ("Was Orion deployed?","Orion was completed."),
    ("What is Orion deadline?","Orion deadline is not 22 February 2027."),
    ("What is Orion approved deadline?","Orion deadline is 22 February 2027."),
    ("What is Orion approved budget?","Orion approved budget is $50000 CAD."),
])
def test_disclosed_negative_holdouts(q,doc):
    r=evidence_answer(q,[row(doc)])
    assert r["answer_coverage"]==0, r
    assert r["response_status"]!="EVIDENCE_REPORTED"

def test_same_document_disagreement():
    r=evidence_answer("Orion deadline?",[row("Orion deadline is 22 February 2027. Orion deadline is 25 February 2027.")])
    assert len(r["contradictions"])==1 and len(r["evidence"])==2
    assert r["answer_coverage"]==0

def test_receipt_hash_and_projection():
    q="Orion approved budget?"
    rows=[row("Orion approved budget is USD 50000."),row("Orion approved budget is USD 70000.","B","LOW")]
    r=evidence_answer(q,rows)
    receipt=build_receipt(q,rows,r,scope="PUBLIC_SYNTHETIC")
    assert receipt_matches(receipt)
    payload=json.loads(receipt["payload_json"])
    assert payload["review_state"]=="UNREVIEWED" and receipt["signature"] is None
    assert len(payload["source_candidates"])==len(rows)
    assert payload["answer"]==r["answer"] and payload["discrepancies"]==r["contradictions"]
    assert not receipt_matches({**receipt,"payload_json":receipt["payload_json"].replace("50000","90000")})
    assert "No prevailing value has been adjudicated" in r["answer"]

def test_real_api_receipt_private_and_public(fixture):
    _,_,q=seed(fixture)
    a=q("What is the approved Atlas deadline and budget?")
    for result,scope in [(a,"PRIVATE_WORKSPACE"),(fixture.get("/api/demo/review").json(),"PUBLIC_SYNTHETIC")]:
        rec=result["review_receipt"]
        assert receipt_matches(rec)
        p=json.loads(rec["payload_json"])
        assert p["scope"]==scope and p["query"]==result["query"]
        assert p["answer"]==result["answer"] and p["coverage"]==result["answer_coverage"]
        assert all(c["document_sha256"] for c in p["source_candidates"])
        assert all(c["authority_basis"]=="USER_DECLARED" for c in p["source_candidates"])
