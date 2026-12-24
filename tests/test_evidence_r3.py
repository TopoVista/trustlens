"""New R3 regression fixtures; no credentials or production data."""
import json
import pytest
from test_review_receipt_r2 import row
from app.knowledge.answer_evidence import evidence_answer
from app.knowledge.review_receipt import build_receipt,receipt_matches,sha

@pytest.mark.parametrize("text",[
    "Apollo has no approved budget of USD 70000.",
    "Apollo approved budget is between USD 70000 and 90000.",
    "Apollo approved budget is USD 70000–90000.",
    "Apollo approved budget is USD 70000 to 90000.",
    "Apollo approved budget is at least USD 70000.",
])
def test_not_scalar(text):
    r=evidence_answer("What is Apollo approved budget?",[row(text)])
    assert r["answer_coverage"]==0 and r["response_status"]!="EVIDENCE_REPORTED"

def test_explicit_negative_status():
    r=evidence_answer("Was Apollo deployed?",[row("Apollo was not deployed.")])
    assert r["answer_coverage"]==1 and "was not deployed" in r["answer"]
    assert len(r["evidence"])==1
    a=evidence_answer("Was Apollo deployed?",[row("Apollo was discussed; Artemis was deployed.")])
    assert a["answer_coverage"]==0

def test_review_all_competing_reports():
    text=" ".join(f"Apollo deadline is {d} March 2027." for d in range(10,17))
    r=evidence_answer("Apollo deadline?",[row(text)])
    assert len(r["evidence"])==7 and len(r["contradictions"])==6
    assert r["answer_coverage"]==0

def test_receipt_canonical_unsigned_only():
    q="Apollo deadline?"
    rows=[row("Apollo deadline is 21 March 2027.")]
    r=evidence_answer(q,rows)
    rec=build_receipt(q,rows,r,scope="PUBLIC_SYNTHETIC")
    assert receipt_matches(rec)
    altered=json.dumps(json.loads(rec["payload_json"]),indent=2)
    assert not receipt_matches({**rec,"payload_json":altered,"sha256":sha(altered)})
    assert not receipt_matches({**rec,"signature":"bogus"})

@pytest.mark.parametrize("text",["Apollo has not been deployed.","Apollo has not yet been deployed.","Apollo was not yet deployed."])
def test_direct_negative_other_grammar(text):
    r=evidence_answer("Was Apollo deployed?",[row(text)])
    assert r["answer_coverage"]==1 and text in r["answer"]

def test_simple_paraphrases():
    assert evidence_answer("When is Apollo due?",[row("Apollo deadline is 22 February 2027.")])["answer_coverage"]==1
    assert evidence_answer("How much money set aside for Apollo?",[row("Apollo budget is USD 50000.")])["answer_coverage"]==1
