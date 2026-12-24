"""R6 independently disclosed temporal/predicate categories, synthetic fixtures."""
import pytest
from test_review_receipt_r2 import row
from app.knowledge.answer_evidence import evidence_answer

@pytest.mark.parametrize("q,doc",[
 ("Was Apollo deployed in 2028?","Apollo was deployed in 2027 before the 2028 launch."),
 ("Was Apollo deployed in 2028?","Apollo was deployed. The report is dated 2028."),
 ("Was Apollo completed and deployed?","Apollo was deployed."),
 ("What is Apollo deadline in May 2028?","Apollo deadline is 2028-06-03."),
 ("What is Apollo deadline on 15 March 2028?","Apollo deadline is 2028-03-17."),
 ("Was Apollo deployed in May 2028?","Apollo was deployed in 2028."),
 ("What is Apollo deadline in Q2 2028?","Apollo deadline is 2028-05-03."),
])
def test_temporal_or_predicate_mismatch(q,doc):
    r=evidence_answer(q,[row(doc)])
    assert r["answer_coverage"]==0 and r["response_status"]!="EVIDENCE_REPORTED"

@pytest.mark.parametrize("q,doc",[
 ("Was Apollo deployed in 2028?","Apollo was deployed in 2028."),
 ("Was Apollo deployed in May 2028?","Apollo was deployed on 10 May 2028."),
 ("Was Apollo deployed on 10 May 2028?","Apollo was deployed on 10 May 2028."),
 ("What is Apollo deadline in May 2028?","Apollo deadline is 2028-05-03."),
 ("What is Apollo deadline on 15 March 2028?","Apollo deadline is 2028-03-15."),
])
def test_exact_temporal_positive(q,doc):
    r=evidence_answer(q,[row(doc)])
    assert r["answer_coverage"]==1,r
