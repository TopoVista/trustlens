"""Exact named project + fiscal budget field, including adjacent source scope."""
import hashlib,json
import pytest
from fastapi.testclient import TestClient
from app.knowledge.answer_evidence import evidence_answer
from app.knowledge.review_receipt import receipt_matches
from app.knowledge import user_storage
from app.models import embeddings,nli
from app.pipeline import generator
from app.main import app

QUERY='What is the approved budget for Project Atlas in FY2026?'
TEXT='FICTIONAL TEST RECORD. Project Atlas, release 2.4. FY2026 approved budget: USD 95,000. Actual spend: USD 90,000.'
CITE='Project Atlas, release 2.4. FY2026 approved budget: USD 95,000.'
FULL='FICTIONAL TEST RECORD — No real company or customer data.\nProject Atlas, release 2.4. QA review dated 24 December 2026. Critical regression case TC-07: FAIL. Critical regression case TC-08: PASS. Release 2.4 has completed development but is not deployed. FY2026 approved budget: USD 95,000. Actual spend: USD 90,000. No final production acceptance is recorded.'
FULL_CITE=FULL[58:290]


def test_exact_360_character_live_fixture():
    assert len(FULL)==360
    r=evidence_answer(QUERY,[row(FULL)])
    assert r['answer_coverage']==1 and r['response_status']=='EVIDENCE_REPORTED'
    ev=r['evidence'][0]
    assert ev['span_start']==58 and ev['span_end']==290 and ev['passage']==FULL_CITE
    assert '95,000' in ev['passage'] and '90,000' not in ev['passage']
    assert ev['chunk_sha256']==hashlib.sha256(FULL.encode()).hexdigest()


@pytest.mark.parametrize('text',[
    FULL.replace('Release 2.4 has','Release 2.5 has'),
    FULL.replace('Critical regression case TC-07: FAIL.','Project Mercury QA review. Critical regression case TC-07: FAIL.'),
    FULL.replace('QA review dated 24 December 2026.','QA review dated 31 February 2026.'),
    FULL.replace('Critical regression case TC-07: FAIL.','Draft budget previously discussed.'),
    FULL.replace('Critical regression case TC-08: PASS.','Other client status: PASS.'),
    FULL.replace('Actual spend: USD 90,000.','Correction: budget is not approved.'),
    FULL.replace('Actual spend: USD 90,000.','Project Mercury actual spend: USD 90,000.'),
    FULL.replace('FY2026 approved budget:', 'FY2025 approved budget:'),
    FULL.replace('Project Atlas, release 2.4.', 'Project Mercury, release 2.4.'),
    FULL.replace('Critical regression case TC-07: FAIL.', 'Critical regression case TC-01: FAIL. Critical regression case TC-02: PASS. Critical regression case TC-07: FAIL.'),
])
def test_full_dossier_scope_breaks(text):
    r=evidence_answer(QUERY,[row(text)])
    assert r['answer_coverage']==0 and not r['evidence'],text
def row(text,title='Fictional test record',doc='doc'):
    return {'text':text,'document_sha256':hashlib.sha256(text.encode()).hexdigest(),'document_title':title,'document_id':doc,'chunk_id':doc+'-chunk','authority_level':'OFFICIAL','location_info':'Section 1'}

def test_exact_false_negative_and_bound_citation():
    r=evidence_answer(QUERY,[row(TEXT)])
    assert r['response_status']=='EVIDENCE_REPORTED' and r['answer_coverage']==1
    assert len(r['evidence'])==1
    ev=r['evidence'][0]
    assert ev['passage']==CITE==TEXT[ev['span_start']:ev['span_end']]
    assert ev['chunk_sha256']==hashlib.sha256(TEXT.encode()).hexdigest()
    assert '90,000' not in r['answer'] and r['confidence']==0
    assert 'not independently verified' in r['assumptions'][0]

@pytest.mark.parametrize('text',[
    'Project Mercury, release 2.4. FY2026 approved budget: USD 95,000.',
    'Project Atlas. Project Mercury. FY2026 approved budget: USD 95,000.',
    'Atlas team discussed Project Mercury. FY2026 approved budget: USD 95,000.',
    'Project Atlas, release 2.4. FY2025 approved budget: USD 95,000.',
    'Project Atlas. 2026 approved budget: USD 95,000.',
    'Project Atlas. FY2026 proposed budget: USD 95,000.',
    'Project Atlas. FY2026 draft approved budget: USD 95,000.',
    'Draft Project Atlas. FY2026 approved budget: USD 95,000.',
    'Draft. Project Atlas. FY2026 approved budget: USD 95,000.',
    'Project Atlas. FY2026 actual spend: USD 95,000.',
    'Project Atlas. FY2026 approved budget: USD 95,000 if confirmed.',
    'Project Atlas. FY2026 approved budget: USD 95,000 to USD 100,000.',
    'Project Atlas. FY2026 approved budget: USD 95,,000.',
    'Project Atlas. FY2026 approved budget: $95,000.',
    'Project Atlas. FY2026 budget: USD 95,000.',
    'Project Atlas. FY2026 approved budget: USD 95,000 and EUR 85,000.',
    'Project Atlas. Release discussion continues. FY2026 approved budget: USD 95,000.',
    'Project Atlas and Project Mercury. FY2026 approved budget: USD 95,000.',
    'Project Atlas, release 2.4. - FY2026 approved budget: USD 95,000.',
    'Project Atlas. FY2026 approved budget: USD 95,000 for Mercury.',
    'Project Atlas. FY2026 approved budget: USD 95,000 (draft).',
    'Project Atlas. FY2026 approved budget: not USD 95,000.',
])
def test_nearby_negative(text):
    r=evidence_answer(QUERY,[row(text)])
    assert r['answer_coverage']==0 and not r['evidence'],text

def test_no_scope_across_chunks_or_draft_title():
    assert not evidence_answer(QUERY,[row('Project Atlas.',doc='a'),row('FY2026 approved budget: USD 95,000.',doc='b')])['evidence']
    assert not evidence_answer(QUERY,[row(TEXT,title='Working draft')])['evidence']

def test_direct_explicit_scope_and_conflicting_reports():
    direct='Project Atlas FY2026 approved budget is USD 96,000.'
    r=evidence_answer(QUERY,[row(direct)])
    assert r['answer_coverage']==1 and r['evidence'][0]['passage']==direct
    r=evidence_answer(QUERY,[row(TEXT,doc='a'),row(direct,doc='b')])
    assert r['answer_coverage']==0 and r['response_status']=='PARTIAL' and len(r['evidence'])==2 and r['contradictions']


def test_real_ingest_local_query_and_receipt(tmp_path,monkeypatch):
    monkeypatch.setattr(user_storage,'USERS_ROOT_DIR',tmp_path/'users');user_storage._USER_CONTEXT_CACHE.clear()
    monkeypatch.setenv('OPENAI_API_KEY','synthetic-inert-sentinel');calls=[]
    def forbid(*args,**kwargs):
        calls.append('provider');raise AssertionError('Unexpected provider')
    monkeypatch.setattr(embeddings,'OpenAI',forbid);monkeypatch.setattr(embeddings.EmbeddingService,'_openai_embed',forbid)
    monkeypatch.setattr(nli,'OpenAI',forbid);monkeypatch.setattr(generator,'OpenAI',forbid)
    h={'x-user-id':'fiscal_fixture'};client=TestClient(app,base_url='http://localhost',client=('127.0.0.1',50000))
    ws=client.get('/api/workspaces',headers=h).json()[0]['id'];path=f'/api/workspaces/{ws}'
    p=client.post(path+'/documents',headers=h,json={'title':'Fictional test record','raw_content':FULL,'authority_level':'OFFICIAL'})
    assert p.status_code==200 and p.json()['ingestion_status']=='READY'
    data=client.post(path+'/query-local',headers=h,json={'query':QUERY}).json()
    assert data['retrieval_mode']=='LOCAL_HASH_V1' and data['answer_coverage']==1
    assert data['evidence'][0]['passage']==FULL_CITE and receipt_matches(data['review_receipt'])
    payload=json.loads(data['review_receipt']['payload_json']);assert payload['source_candidates'][0]['chunk_sha256']==data['evidence'][0]['chunk_sha256']
    s=client.post(path+'/query-local/stream',headers=h,json={'query':QUERY})
    assert s.status_code==200
    result=json.loads(next(b.split('data: ',1)[1] for b in s.text.split('\n\n') if b.startswith('event: result')))
    assert result['retrieval_mode']=='LOCAL_HASH_V1' and result['evidence'][0]['passage']==FULL_CITE
    assert receipt_matches(result['review_receipt']) and calls==[]
    user_storage._USER_CONTEXT_CACHE.clear()
