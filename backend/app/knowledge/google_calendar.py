"""Explicit, owner-scoped Google Calendar handoff for private evidence requests.

No refresh tokens, persistent credentials, incoming mail, attendee invitations,
source content, or automatic actions. A process restart disconnects the session.
"""
import base64
import hashlib
import os
import secrets
import threading
import time
from datetime import date, timedelta
from urllib.parse import urlencode, quote, urlparse

import httpx

from app.knowledge.evidence_requests import EvidenceRequests, RequestConflict, _digest

SCOPE = 'https://www.googleapis.com/auth/calendar.app.created'
AUTH_URL = 'https://accounts.google.com/o/oauth2/v2/auth'
TOKEN_URL = 'https://oauth2.googleapis.com/token'
REVOKE_URL = 'https://oauth2.googleapis.com/revoke'
API = 'https://www.googleapis.com/calendar/v3'


class CalendarUnavailable(Exception):
    pass


class GoogleCalendarProvider:
    def __init__(self, client_id, client_secret, redirect_uri):
        self.client_id, self.client_secret, self.redirect_uri = client_id, client_secret, redirect_uri

    def authorize_url(self, state, verifier):
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
        return AUTH_URL + '?' + urlencode(dict(client_id=self.client_id, redirect_uri=self.redirect_uri,
            response_type='code', scope=SCOPE, state=state, code_challenge=challenge,
            code_challenge_method='S256', access_type='online', prompt='consent', include_granted_scopes='false'))

    def exchange(self, code, verifier):
        return self._request('POST', TOKEN_URL, data=dict(client_id=self.client_id,
            client_secret=self.client_secret, redirect_uri=self.redirect_uri, grant_type='authorization_code',
            code=code, code_verifier=verifier))

    def _request(self, method, url, **kwargs):
        try:
            with httpx.Client(timeout=8, follow_redirects=False) as client:
                response = client.request(method, url, **kwargs)
                response.raise_for_status()
                if response.status_code == 204 or not response.content:
                    return {}
                return response.json()
        except (httpx.HTTPError, ValueError):
            raise CalendarUnavailable('Google Calendar request failed or outcome is uncertain.') from None

    def create_calendar(self, token):
        result=self._request('POST', API+'/calendars', json={'summary':'TrustLens follow-ups'},
                             headers={'Authorization':'Bearer '+token})
        if not isinstance(result,dict) or not isinstance(result.get('id'),str) or not result['id']:
            raise CalendarUnavailable('Google did not confirm the calendar identity.')
        return result['id']

    def create_event(self, token, calendar, event):
        return self._request('POST', API+'/calendars/'+quote(calendar,safe='')+'/events?sendUpdates=none',
                             json=event, headers={'Authorization':'Bearer '+token})

    def revoke(self, token):
        self._request('POST', REVOKE_URL, data={'token':token})


class CalendarSessions:
    """Bounded per-process security context; exact owner+workspace binding."""
    def __init__(self, provider, now=time.time):
        self.provider, self.now = provider, now
        self.pending, self.sessions = {}, {}
        self.lock = threading.RLock()

    def _purge(self):
        now = self.now()
        for records in (self.pending, self.sessions):
            for k in list(records):
                if records[k]['expires'] <= now:
                    del records[k]

    def start(self, key):
        with self.lock:
            self._purge()
            if key in self.sessions: raise RequestConflict('Disconnect the current Calendar session first.')
            if len(self.pending) >= 100 and key not in self.pending:
                raise CalendarUnavailable('Too many pending connections.')
            state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
            self.pending[key] = dict(state=state, verifier=verifier, expires=self.now()+300)
            return self.provider.authorize_url(state, verifier)

    def complete(self, key, state, code):
        with self.lock:
            self._purge()
            pending = self.pending.get(key)
            if not pending or not secrets.compare_digest(pending['state'],state):
                raise RequestConflict('Invalid or expired Calendar authorization.')
            del self.pending[key]  # one use, including ambiguous exchange failures
            if len(self.sessions) >= 100: raise CalendarUnavailable('Too many active connections.')
            result = self.provider.exchange(code, pending['verifier'])
            if not isinstance(result, dict) or set(str(result.get('scope','')).split()) != {SCOPE} or str(result.get('token_type','')).lower() != 'bearer':
                raise CalendarUnavailable('Google did not grant only the requested Calendar scope.')
            token, expiry = result.get('access_token'), result.get('expires_in')
            if not isinstance(token,str) or not token or len(token)>8192 or not isinstance(expiry,int) or not 30<=expiry<=3600:
                raise CalendarUnavailable('Google returned an invalid Calendar session.')
            self.sessions[key]=dict(token=token, expires=self.now()+expiry-15, calendar=None, generation=secrets.token_hex(16))

    def status(self,key):
        with self.lock:
            self._purge()
            return {'connected':key in self.sessions,'provider':'google_calendar','scope':SCOPE,
                    'expires_at': self.sessions[key]['expires'] if key in self.sessions else None}

    def disconnect(self,key):
        with self.lock:
            self.pending.pop(key,None)
            session=self.sessions.pop(key,None)
            if session:
                self.provider.revoke(session['token'])

    def generation(self,key):
        with self.lock:
            self._purge()
            if key not in self.sessions: raise CalendarUnavailable('Connect Google Calendar first.')
            return self.sessions[key]['generation']

    def create_event(self,key,generation,event):
        with self.lock:
            self._purge()
            s=self.sessions.get(key)
            if not s or s['generation']!=generation:
                raise CalendarUnavailable('Calendar authorization changed or expired.')
            if not s['calendar']:
                s['calendar']=self.provider.create_calendar(s['token'])
            result=self.provider.create_event(s['token'],s['calendar'],event)
            if not isinstance(result,dict) or result.get('id')!=event['id']:
                raise CalendarUnavailable('Google did not confirm the intended event identity.')
            return result['id']


def configured_provider():
    if os.getenv('TRUSTLENS_GOOGLE_CALENDAR_ENABLED')!='true': return None
    cid, secret, redirect=(os.getenv(k,'') for k in ('TRUSTLENS_GOOGLE_CLIENT_ID','TRUSTLENS_GOOGLE_CLIENT_SECRET','TRUSTLENS_GOOGLE_REDIRECT_URI'))
    u=urlparse(redirect)
    if not cid or not secret or u.scheme!='https' or not u.netloc or u.username or u.password or u.query or u.fragment or u.path!='/google-calendar-callback.html':
        return None
    return GoogleCalendarProvider(cid,secret,redirect)


class CalendarHandoff(EvidenceRequests):
    def _event(self,conn,workspace,ticket_id,version):
        row=self._ticket(conn,workspace,ticket_id)
        if row['row_version']!=version or row['state'] not in {'OPEN','REPLY_RECORDED'}:
            raise RequestConflict('Request changed or closed. Review again.')
        if self._source(conn,workspace,row['source_id'],write=True)['revision']!=row['source_revision']:
            raise RequestConflict('Source revision changed. Review again.')
        try:
            due=date.fromisoformat(row['due_date']); end=due+timedelta(days=1)
        except (ValueError,OverflowError):
            raise RequestConflict('A valid due date is required.') from None
        return {'id':'tl'+_digest([workspace,ticket_id])[:40],
                'summary':'TrustLens evidence follow-up','start':{'date':due.isoformat()},'end':{'date':end.isoformat()},
                'status':'tentative','visibility':'private','transparency':'transparent','reminders':{'useDefault':False}}

    def preview(self,workspace,owner,ticket_id,version,generation):
        with self._transaction(workspace,owner,write=True) as conn:
            event=self._event(conn,workspace,ticket_id,version)
            return {'event':event,'review_hash':_digest([owner,generation,version,event]),'version':version}

    def receipt(self,workspace,owner,ticket_id):
        with self._transaction(workspace,owner) as conn:
            self._ticket(conn,workspace,ticket_id)
            row=conn.execute("SELECT status,event_id,request_version FROM calendar_handoffs WHERE ticket_id=?",(ticket_id,)).fetchone()
            return dict(row) if row else None

    def execute(self,workspace,owner,ticket_id,version,generation,review_hash,sessions):
        with self._transaction(workspace,owner,write=True) as conn:
            event=self._event(conn,workspace,ticket_id,version)
            if not secrets.compare_digest(review_hash,_digest([owner,generation,version,event])):
                raise RequestConflict('Calendar preview changed. Review again.')
            existing=conn.execute('SELECT status,event_id FROM calendar_handoffs WHERE ticket_id=?',(ticket_id,)).fetchone()
            if existing:
                return {'status':existing['status'],'event_id':existing['event_id'],'replayed':True}
            conn.execute('INSERT INTO calendar_handoffs (ticket_id,request_version,event_id,status) VALUES (?,?,?,?)',(ticket_id,version,event['id'],'PENDING_UNKNOWN'))
        # A crash/timeout after reservation cannot cause another provider write.
        # Do not hold the database lock during a bounded network operation.
        try:
            event_id=sessions.create_event((owner,workspace),generation,event)
        except Exception:
            return {'status':'PENDING_UNKNOWN','event_id':event['id'],'replayed':False}
        with self._transaction(workspace,owner,write=True) as conn:
            conn.execute('UPDATE calendar_handoffs SET status=? WHERE ticket_id=? AND request_version=?',('CONFIRMED',ticket_id,version))
        return {'status':'CONFIRMED','event_id':event_id,'replayed':False}
