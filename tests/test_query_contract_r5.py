"""Independent-category regressions for exact value questions."""
import pytest
from test_review_receipt_r2 import row
from app.knowledge.answer_evidence import evidence_answer

@pytest.mark.parametrize("q,doc",[
 ("Who approved Apollo budget?","Apollo approved budget is USD 71000."),
 ("Why was Apollo budget approved?","Apollo approved budget is USD 71000."),
 ("What is Apollo FY2027 budget?","Apollo budget is USD 71000 as of 2027."),
 ("What is Apollo budget?","Apollo actual spend is USD 71000."),
 ("What is Apollo actual expenditure?","Apollo budget is USD 71000."),
 ("What is Apollo final budget?","Apollo budget is USD 71000."),
 ("What is Apollo approved budget?","Apollo budget is USD 71000 as of Artemis approved procurement."),
])
def test_wrong_exact_value_question(q,doc):
    r=evidence_answer(q,[row(doc)])
    assert r["answer_coverage"]==0 and r["response_status"]!="EVIDENCE_REPORTED"

@pytest.mark.parametrize("q,doc",[
 ("What is Apollo final budget?","Apollo final budget is USD 71000."),
 ("What is Apollo current budget?","Apollo current budget is USD 71000."),
 ("What is Apollo 2027 budget?","Apollo 2027 budget is USD 71000 as of 2026."),
 ("What is Apollo FY2027 budget?","Apollo FY2027 budget is USD 71000 as of 2026."),
 ("What is Apollo 2027 deadline?","Apollo deadline is 10 March 2027."),
])
def test_direct_qualified_value(q,doc):
    r=evidence_answer(q,[row(doc)])
    assert r["answer_coverage"]==1, r

def test_topical_explain_request_not_treated_as_exact_fact():
    r=evidence_answer("Explain Apollo budget?",[row("Apollo budget is USD 71000.")])
    assert r["answer_coverage"]==0 and r["response_status"]=="INSUFFICIENT_EVIDENCE"
