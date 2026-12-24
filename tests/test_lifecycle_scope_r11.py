"""Explicit requested lifecycle is distinct from any matching amount."""
import hashlib
from app.knowledge.answer_evidence import evidence_answer


def rows(*texts):
    return [dict(document_id=f'd{i}',chunk_id=f'c{i}',document_title=f'Report {i}',text=text,authority_level=authority,score=1.0)
            for i,(authority,text) in enumerate(texts)]


def test_proposal_question_prefers_exact_report_not_higher_authority_approval():
    chunks=rows(('OFFICIAL','Rivet approved budget is USD 41,000.'),('MEDIUM','Rivet proposed budget is USD 52,000.'))
    result=evidence_answer('What is the proposed Rivet budget?',chunks)
    assert result['answer_coverage']==1 and result['response_status']=='PARTIAL'
    assert result['claims'][0]['statement']==chunks[1]['text']
    assert result['contradictions'][0]['cause']=='PROPOSED_VS_REPORTED'
    for ref in result['evidence']:
        text=chunks[int(ref['chunk_id'][1:])]['text']
        assert text[ref['span_start']:ref['span_end']]==ref['passage']
        assert hashlib.sha256(text.encode()).hexdigest()==ref['chunk_sha256']


def test_proposed_request_does_not_substitute_approved_or_planned_amount():
    for statement in ('Rivet approved budget is USD 41,000.','Rivet planned budget is USD 41,000.'):
        result=evidence_answer('What is the proposed Rivet budget?',rows(('OFFICIAL',statement)))
        assert result['answer_coverage']==0 and result['response_status'] in {'PARTIAL','INSUFFICIENT_EVIDENCE'}


def test_actual_request_distinguishes_approved_and_actual_budget_not_spend():
    chunks=rows(('OFFICIAL','Helix approved budget is USD 81,000.'),('MEDIUM','Helix actual budget is USD 79,000.'))
    result=evidence_answer('What is the actual Helix budget?',chunks)
    assert result['answer_coverage']==1 and result['claims'][0]['statement']==chunks[1]['text']
    assert evidence_answer('What is the actual Helix budget?',chunks[:1])['answer_coverage']==0
    assert evidence_answer('What is Helix actual spending?',chunks)['answer_coverage']==0


def test_mixed_lifecycle_is_unresolved_and_plain_question_unchanged():
    chunks=rows(('OFFICIAL','Rivet approved budget is USD 41,000.'),('MEDIUM','Rivet proposed budget is USD 52,000.'))
    assert evidence_answer('What is the approved or proposed Rivet budget?',chunks)['answer_coverage']==0
    assert evidence_answer('What is the Rivet budget?',chunks)['claims'][0]['statement']==chunks[0]['text']


def test_explicit_proposed_deadline_requires_scope_matched_proposal():
    chunks=rows(('OFFICIAL','Nimbus final deadline is 12 March 2028.'),('MEDIUM','Nimbus proposed deadline is 13 March 2028.'))
    answer=evidence_answer('What is the proposed Nimbus deadline?',chunks)
    assert answer['answer_coverage']==1 and answer['claims'][0]['statement']==chunks[1]['text']
    assert evidence_answer('What is the proposed Nimbus deadline?',chunks[:1])['answer_coverage']==0


def test_approved_vs_actual_is_notice_in_both_orders_and_no_truth_verdict():
    chunks=rows(('OFFICIAL','Vega approved budget is USD 33,000.'),('OFFICIAL','Vega actual budget is USD 24,000.'))
    for query,primary in [('What is Vega approved budget?',chunks[0]['text']),('What is Vega actual budget?',chunks[1]['text'])]:
        r=evidence_answer(query,chunks)
        assert r['answer_coverage']==1 and r['claims'][0]['statement']==primary
        c=r['contradictions'][0]
        assert c['cause']==c['relationship']=='LIFECYCLE_DIFFERENCE'
        assert c['comparability']=='DISTINCT_LIFECYCLE' and c['severity']=='NOTICE'
        assert c['verdict']=='NOT_ADJUDICATED'
    r=evidence_answer('What is Vega budget?',chunks)
    assert r['answer_coverage']==0 and 'lifecycle qualifiers' in ' '.join(r['unknowns'])


def test_same_stage_discrepancy_high_and_unrelated_scope_never_cited():
    chunks=rows(('OFFICIAL','Vega approved budget is USD 33,000.'),('OFFICIAL','Vega approved budget is USD 34,000.'),('OFFICIAL','Mercury approved budget is USD 91,000.'))
    r=evidence_answer('What is Vega approved budget?',chunks)
    assert r['answer_coverage']==0 and len(r['contradictions'])==1
    c=r['contradictions'][0]
    assert c['cause']=='VALUE_DISCREPANCY' and c['comparability']=='POTENTIALLY_COMPARABLE' and c['severity']=='HIGH' and c['verdict']=='NOT_ADJUDICATED'
    assert all(e['document_id']!='d2' for e in r['evidence'])


def test_explicit_revision_not_automatic_replacement_and_superseded_proposal_uncovered():
    chunks=rows(('OFFICIAL','Vega revised budget is USD 33,000.'),('MEDIUM','Vega superseded budget is USD 34,000.'))
    r=evidence_answer('What is Vega budget?',chunks)
    c=r['contradictions'][0]
    assert c['cause']=='REVISION_CANDIDATE' and c['severity']=='NOTICE' and c['verdict']=='NOT_ADJUDICATED'
    assert 'No chronological precedence' in c['explanation']
    r=evidence_answer('What is Vega proposed budget?',rows(('OFFICIAL','Vega superseded proposed budget is USD 34,000.')))
    assert r['answer_coverage']==0


def test_unknown_lifecycle_is_notice_not_comparable_and_missing_approval_explained():
    chunks=rows(('OFFICIAL','Vega approved budget is USD 33,000.'),('MEDIUM','Vega budget is USD 34,000.'))
    r=evidence_answer('What is Vega approved budget?',chunks)
    c=r['contradictions'][0]
    assert c['cause']=='LIFECYCLE_UNSPECIFIED' and c['comparability']=='LIFECYCLE_UNSPECIFIED' and c['severity']=='NOTICE'
    missing=evidence_answer('What is Vega approved budget?',chunks[1:])
    assert missing['answer_coverage']==0 and 'No explicitly approved report matched' in ' '.join(missing['unknowns'])


def test_relationship_receipt_is_canonical_and_never_adjudicated():
    from app.knowledge.review_receipt import build_receipt,receipt_matches
    import json
    chunks=rows(('OFFICIAL','Vega approved budget is USD 33,000.'),('OFFICIAL','Vega actual budget is USD 24,000.'))
    q='What is Vega approved budget?'
    r=evidence_answer(q,chunks)
    receipt=build_receipt(q,chunks,r,scope='synthetic')
    assert receipt_matches(receipt)
    d=json.loads(receipt['payload_json'])['discrepancies'][0]
    assert d['comparability']=='DISTINCT_LIFECYCLE' and d['verdict']=='NOT_ADJUDICATED' and d['severity']=='NOTICE'
