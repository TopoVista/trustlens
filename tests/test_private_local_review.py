"""Provider-free private ingest, review, receipt and compatibility contract."""
import json
import numpy as np
from fastapi.testclient import TestClient
from app.main import app
from app.knowledge import user_storage
from app.knowledge.review_receipt import receipt_matches
from app.models import embeddings, nli


def test_private_review_no_model_calls_even_with_synthetic_key(tmp_path, monkeypatch):
    monkeypatch.setattr(user_storage, 'USERS_ROOT_DIR', tmp_path/'users')
    user_storage._USER_CONTEXT_CACHE.clear()
    monkeypatch.setenv('OPENAI_API_KEY', 'synthetic-inert-sentinel')
    calls=[]
    def forbidden(*a, **k):
        calls.append('provider')
        raise AssertionError('Unexpected provider call')
    monkeypatch.setattr(embeddings, 'OpenAI', forbidden)
    monkeypatch.setattr(embeddings.EmbeddingService, '_openai_embed', forbidden)
    monkeypatch.setattr(nli, 'OpenAI', forbidden)
    headers={'x-user-id':'local_review_synthetic'}
    client=TestClient(app,base_url='http://localhost',client=('127.0.0.1',50000))
    ws=client.get('/api/workspaces',headers=headers).json()[0]['id']
    base=f'/api/workspaces/{ws}'
    for title,text,authority in [
        ('Approved fixture','Atlas delivery deadline is 22 February 2027. Approved budget is USD 95,000.','OFFICIAL'),
        ('Draft fixture','Atlas delivery deadline is 15 February 2027. Proposed budget is USD 120,000.','MEDIUM')]:
        res=client.post(base+'/documents',headers=headers,json={'title':title,'raw_content':text,'authority_level':authority})
        assert res.status_code==200, res.text
        assert res.json()['ingestion_status']=='READY'
    repo=user_storage.get_user_context('local_review_synthetic').repo
    chunks=repo.get_chunks(ws)
    assert len(chunks)>=2
    # Previous provider vector at same dimensions must not be reused.
    for chunk in chunks:
        repo.set_chunk_embedding(ws,chunk['id'],np.zeros(512,dtype=np.float32).tobytes(),512,'old-provider-model')
    query={'query':'What is the reported Atlas delivery deadline? What is the approved budget? Is there a conflict between sources? Is actual implementation status known?'}
    for path in ['/query-local','/query']:
        res=client.post(base+path,headers=headers,json=query)
        assert res.status_code==200,res.text
        data=res.json()
        assert data['retrieval_mode']=='LOCAL_HASH_V1'
        assert data['evidence'] and data['contradictions'] and data['unknowns']
        rec=data['review_receipt']
        assert receipt_matches(rec)
        payload=json.loads(rec['payload_json'])
        assert payload['retrieval_mode']=='LOCAL_HASH_V1'
        assert len(payload['source_candidates'])>=2
    for path in ['/query-local/stream','/query/stream']:
        res=client.post(base+path,headers=headers,json=query)
        assert res.status_code==200,res.text
        blocks=res.text.split('\n\n')
        data=json.loads(next(b.split('data: ',1)[1] for b in blocks if b.startswith('event: result')))
        assert data['retrieval_mode']=='LOCAL_HASH_V1' and receipt_matches(data['review_receipt'])
    assert all(tag=='LOCAL_HASH_V1' for _,tag in repo.get_chunk_embeddings(ws).values())
    assert client.post(base+'/query-local',headers={'x-user-id':'different_synthetic_owner'},json=query).status_code==404
    assert calls==[]
    user_storage._USER_CONTEXT_CACHE.clear()
