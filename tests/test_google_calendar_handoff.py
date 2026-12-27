"""Synthetic provider only. Tests never contact Google or grant permission."""
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from urllib.parse import urlparse,parse_qs
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.api import google_calendar
from app.knowledge import user_storage
from app.knowledge.db import get_db_connection
from app.knowledge.google_calendar import CalendarSessions,SCOPE,GoogleCalendarProvider

class FakeProvider:
    def __init__(self):
        self.events=[]; self.calendars=[]; self.revoked=[]; self.fail=False; self.scope=SCOPE
    def authorize_url(self,state,verifier):
        assert len(verifier)>=43
        return 'https://example.invalid/?state='+state
    def exchange(self,code,verifier):
        assert code=='fake-code'; assert len(verifier)>=43
        return {'scope':self.scope,'access_token':'fake-token','expires_in':120,'token_type':'Bearer'}
    def create_calendar(self,token):
        assert token=='fake-token'; self.calendars.append(token);return 'fake-calendar'
    def create_event(self,token,calendar,event):
        assert token=='fake-token' and calendar=='fake-calendar'; self.events.append(event)
        if self.fail:raise RuntimeError('timeout after write')
        return {'id':event['id']}
    def revoke(self,token): self.revoked.append(token)

@pytest.fixture
def setup(tmp_path,monkeypatch):
    monkeypatch.delenv('DATABASE_URL',raising=False)
    monkeypatch.setattr(user_storage,'USERS_ROOT_DIR',tmp_path/'users');user_storage._USER_CONTEXT_CACHE.clear()
    provider=FakeProvider(); now=[100.]; session=CalendarSessions(provider,now=lambda:now[0]); monkeypatch.setattr(google_calendar,'_runtime',session)
    h={'x-user-id':'calendar_alice'}; other={'x-user-id':'calendar_bob'}
    with TestClient(app,base_url='http://localhost',client=('127.0.0.1',50000)) as c:
        ws=c.get('/api/workspaces',headers=h).json()[0]['id'];ctx=user_storage.get_user_context('calendar_alice'); source=ctx.repo.add_document(ws,'Test','test.txt','txt','Synthetic private corpus')
        root=f'/api/workspaces/{ws}'; url=root+'/google-calendar'; req=root+'/evidence-requests'; rev=c.get(f'{req}/sources/{source}/revision',headers=h).json()['revision']
        ticket=str(uuid4()); base={'ticket_id':ticket,'expected_version':1}
        assert c.post(req,headers=h,json={'id':ticket,'source_id':source,'expected_revision':rev,'question':'Private question text','owner_label':'Private name','due_date':'2027-01-05'}).status_code==200
        yield c,h,other,url,base,provider,now,ctx,source
    user_storage._USER_CONTEXT_CACHE.clear()

def connect(c,h,url):
    state=parse_qs(urlparse(c.post(url+'/authorize',headers=h).json()['authorization_url']).query)['state'][0]
    data={'state':state,'code':'fake-code'}
    assert c.post(url+'/complete',headers=h,json=data).status_code==200
    return data

def test_review_owner_replay_and_minimization(setup):
    c,h,other,url,base,p,now,*_=setup
    assert c.post(url+'/preview',headers=h,json=base).status_code==503
    assert c.post(url+'/authorize',headers=other).status_code==404
    auth=connect(c,h,url)
    assert c.post(url+'/complete',headers=h,json=auth).status_code==409
    assert c.post(url+'/complete',headers=other,json=auth).status_code==404
    preview=c.post(url+'/preview',headers=h,json=base).json()
    assert 'Private' not in str(preview) and not p.events
    assert preview['event']['end']['date']=='2027-01-06'
    assert c.post(url+'/confirm',headers=h,json={**base,'review_hash':'0'*64}).status_code==409
    confirm={**base,'review_hash':preview['review_hash']}
    assert c.post(url+'/confirm',headers=other,json=confirm).status_code==404
    a=c.post(url+'/confirm',headers=h,json=confirm).json();b=c.post(url+'/confirm',headers=h,json=confirm).json()
    assert a['status']==b['status']=='CONFIRMED' and not a['replayed'] and b['replayed']
    assert c.get(url+'/receipts/'+base['ticket_id'],headers=h).json()['receipt']['status']=='CONFIRMED'
    assert c.get(url+'/receipts/'+base['ticket_id'],headers=other).status_code==404
    assert len(p.events)==len(p.calendars)==1
    assert c.post(url+'/disconnect',headers=h).json()['connected'] is False and p.revoked==['fake-token']
    assert c.post(url+'/confirm',headers=h,json=confirm).status_code==503

def test_expiry_and_broad_scope_fail_closed(setup):
    c,h,other,url,base,p,now,*_=setup
    state=parse_qs(urlparse(c.post(url+'/authorize',headers=h).json()['authorization_url']).query)['state'][0]
    now[0]+=301
    assert c.post(url+'/complete',headers=h,json={'state':state,'code':'fake-code'}).status_code==409
    p.scope=SCOPE+' other'
    state=parse_qs(urlparse(c.post(url+'/authorize',headers=h).json()['authorization_url']).query)['state'][0]
    assert c.post(url+'/complete',headers=h,json={'state':state,'code':'fake-code'}).status_code==503
    p.scope=SCOPE;connect(c,h,url); preview=c.post(url+'/preview',headers=h,json=base).json();now[0]+=121
    assert c.post(url+'/confirm',headers=h,json={**base,'review_hash':preview['review_hash']}).status_code==503
    assert not p.events

def test_stale_revision_and_uncertain_delivery(setup):
    c,h,other,url,base,p,now,ctx,source=setup
    connect(c,h,url); preview=c.post(url+'/preview',headers=h,json=base).json(); confirm={**base,'review_hash':preview['review_hash']}
    conn=get_db_connection(ctx.db_path)
    with conn:conn.execute('UPDATE documents SET raw_content=? WHERE id=?',('Changed corpus',source))
    assert c.post(url+'/confirm',headers=h,json=confirm).status_code==409 and not p.events
    with conn:conn.execute('UPDATE documents SET raw_content=? WHERE id=?',('Synthetic private corpus',source))
    conn.close();p.fail=True
    a=c.post(url+'/confirm',headers=h,json=confirm).json(); b=c.post(url+'/confirm',headers=h,json=confirm).json()
    assert a['status']==b['status']=='PENDING_UNKNOWN' and b['replayed'] and len(p.events)==1

def test_oauth_provider_authorization_shape():
    p=GoogleCalendarProvider('synthetic-client','secret','https://example.invalid/callback')
    u=parse_qs(urlparse(p.authorize_url('synthetic-state','synthetic-verifier')).query)
    assert u['scope']==[SCOPE] and u['code_challenge_method']==['S256'] and u['access_type']==['online']
    assert 'secret' not in str(u) and 'synthetic-verifier' not in str(u)

def test_parallel_confirm_same_ticket_and_later_version(setup):
    c,h,other,url,base,p,now,*_=setup
    connect(c,h,url); preview=c.post(url+'/preview',headers=h,json=base).json(); confirm={**base,'review_hash':preview['review_hash']}
    def send(_):return c.post(url+'/confirm',headers=h,json=confirm).json()
    with ThreadPoolExecutor(max_workers=2) as pool: results=list(pool.map(send,range(2)))
    assert len(p.events)==1 and sorted(r['replayed'] for r in results)==[False,True]
    req=url.rsplit('/',1)[0]+'/evidence-requests/'+base['ticket_id']+'/transitions'
    assert c.post(req,headers=h,json={'operation_id':str(uuid4()),'expected_version':1,'action':'record_reply','reply_summary':'Synthetic reply summary for review'}).status_code==200
    assert c.post(url+'/confirm',headers=h,json=confirm).status_code==409
    nv={**base,'expected_version':2}; new=c.post(url+'/preview',headers=h,json=nv).json()
    assert c.post(url+'/confirm',headers=h,json={**nv,'review_hash':new['review_hash']}).json()['replayed'] is True
    assert len(p.events)==1

def test_not_configured_no_provider_network(setup,monkeypatch):
    c,h,other,url,base,p,now,*_=setup
    monkeypatch.setattr(google_calendar,'_runtime',None); monkeypatch.delenv('TRUSTLENS_GOOGLE_CALENDAR_ENABLED',raising=False)
    assert c.get(url,headers=h).json()=={'configured':False,'connected':False}
    assert c.post(url+'/authorize',headers=h).status_code==503
    assert c.post(url+'/authorize',headers=other).status_code==404
    assert not p.events

def test_adapter_uses_fixed_endpoints_and_no_attendees(monkeypatch):
    p=GoogleCalendarProvider('synthetic-client','synthetic-secret','https://example.invalid/callback')
    calls=[]
    def fake(method,url,**kwargs):
        calls.append((method,url,kwargs));return {'id':'synthetic-id'}
    monkeypatch.setattr(p,'_request',fake)
    p.exchange('synthetic-code','synthetic-pkce');p.create_calendar('synthetic-token')
    p.create_event('synthetic-token','synthetic/cal',{'id':'synthetic-id','summary':'Test'});p.revoke('synthetic-token')
    assert [call[0] for call in calls]==['POST']*4
    assert calls[2][1].endswith('/synthetic%2Fcal/events?sendUpdates=none')
    assert 'attendees' not in calls[2][2]['json']


def test_invalid_callback_never_reflects_submitted_code(setup):
    c,h,other,url,*_=setup
    r=c.post(url+'/complete',headers=h,json={'state':'bad','code':'synthetic-private-code'})
    assert r.status_code==422 and 'synthetic-private-code' not in r.text
