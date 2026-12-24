"""R4 disclosed categories; synthetic fixtures distinct from independent unseen set."""
import pytest
from test_review_receipt_r2 import row
from app.knowledge.answer_evidence import evidence_answer

@pytest.mark.parametrize("q,doc",[
 ("What is Apollo approved budget?","Apollo approved budget isn't USD 71000."),
 ("What is Apollo budget?","Apollo budget could be USD 71000."),
 ("What is Apollo approved budget?","Apollo allegedly approved budget is USD 71000."),
 ("What is Apollo current budget?","Apollo budget was USD 71000 in 2024."),
 ("What is the budget?","Apollo budget is USD 71000. Artemis budget is USD 71000."),
 ("Was Apollo deployed?","Apollo was completed and Artemis was deployed."),
 ("What is Apollo budget?","Apollo budget team was discussing USD 71000."),
 ("What is Apollo approved budget?","Apollo budget is signed but no approval was given for USD 71000."),
])
def test_proposition_gates(q,doc):
    r=evidence_answer(q,[row(doc)])
    assert r["answer_coverage"]==0 and r["response_status"]!="EVIDENCE_REPORTED"

def test_equivalent_negation_not_conflict():
    r=evidence_answer("Was Apollo deployed?",[row("Apollo was not deployed."),row("Apollo wasn't deployed.","B")])
    assert r["answer_coverage"]==1 and len(r["contradictions"])==0
    assert len(r["evidence"])>=1

def test_positive_negative_disagree():
    r=evidence_answer("Was Apollo deployed?",[row("Apollo was deployed."),row("Apollo was not deployed.","B")])
    assert r["answer_coverage"]==0 and len(r["contradictions"])==1

def test_current_explicit_report():
    r=evidence_answer("What is Apollo current budget?",[row("Apollo current budget is USD 71000.")])
    assert r["answer_coverage"]==1

def test_alleged_approval_remains_unknown():
    r=evidence_answer("What is Apollo approved budget?",[row("Apollo approved budget is USD 71000."),row("Apollo allegedly approved budget is USD 91000.","B")])
    assert r["answer_coverage"]<=1
    assert "91000" not in r["answer"] or r["response_status"]=="PARTIAL"
