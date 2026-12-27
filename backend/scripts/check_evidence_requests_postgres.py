"""Run only against the disposable loopback CI PostgreSQL service."""
import os
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse
from uuid import uuid4

dsn=os.getenv("TRUSTLENS_TEST_POSTGRES_DSN","")
url=urlparse(dsn)
if (os.getenv("TRUSTLENS_DISPOSABLE_POSTGRES")!="1" or
    os.getenv("DATABASE_URL") or url.scheme!="postgresql" or
    url.hostname!="127.0.0.1" or url.port!=5432 or
    url.path!="/trustlens_fixture" or url.username!="fixture" or url.query or url.fragment):
    raise SystemExit("Refusing non-fixture PostgreSQL connection")
os.environ["DATABASE_URL"]=dsn

from app.knowledge.db import ensure_schema,get_db_connection
from app.knowledge.repository import KnowledgeRepository
from app.knowledge.evidence_requests import EvidenceRequests,RequestConflict,RequestNotFound
from app.knowledge.google_calendar import CalendarHandoff

def must_reject(exc,fn,*args):
    try:
        fn(*args)
    except exc:
        return
    raise AssertionError(f"Expected {exc.__name__}")

ensure_schema()
store=KnowledgeRepository()
owner="synthetic_owner_"+uuid4().hex
workspace=store.create_workspace("Disposable fixture",owner_user_id=owner)["id"]
source=store.add_document(workspace,"Synthetic atlas policy","fixture.txt","text","Atlas retention is 30 days.")
tickets=EvidenceRequests()
revision=tickets.revision(workspace,owner,source)["revision"]
identifier=str(uuid4())
args=(workspace,owner,identifier,source,revision,"Clarify the retention exception.","Operations","2027-01-05")
def create(): return EvidenceRequests().create(*args)
with ThreadPoolExecutor(max_workers=2) as pool:
    result=list(pool.map(lambda _:create(),range(2)))
assert sorted(x["replayed"] for x in result)==[False,True]
# Instantiate a new repository to prove records are stored in PostgreSQL.
assert EvidenceRequests().inspect(workspace,owner,identifier)["freshness"]=="current"
assert EvidenceRequests().list(workspace,owner)[0]["id"]==identifier
must_reject(RequestNotFound,tickets.inspect,workspace,"other_synthetic_user",identifier)
op_id=str(uuid4())
def reply():
    return EvidenceRequests().transition(workspace,owner,identifier,op_id,1,"record_reply","Synthetic unverified reply awaiting human review.")
with ThreadPoolExecutor(max_workers=2) as pool:
    result=list(pool.map(lambda _:reply(),range(2)))
assert sorted(x["replayed"] for x in result)==[False,True]
assert all(x["row_version"]==2 and x["state"]=="REPLY_RECORDED" for x in result)
must_reject(RequestConflict,tickets.transition,workspace,owner,identifier,op_id,1,"record_reply","Different candidate.")
must_reject(RequestConflict,tickets.transition,workspace,owner,identifier,str(uuid4()),1,"close_review","")
with get_db_connection() as conn:
    conn.execute("UPDATE documents SET raw_content=? WHERE workspace_id=? AND id=?",("Revised retention is 90 days.",workspace,source))
assert tickets.inspect(workspace,owner,identifier)["freshness"]=="stale"
must_reject(RequestConflict,tickets.transition,workspace,owner,identifier,str(uuid4()),2,"close_review","")
rev2=tickets.revision(workspace,owner,source)["revision"]
fresh_id=str(uuid4())
tickets.create(workspace,owner,fresh_id,source,rev2,"Review revised policy exception.","Operations","")
tickets.transition(workspace,owner,fresh_id,str(uuid4()),1,"record_reply","New synthetic reply needs review.")
closed=tickets.transition(workspace,owner,fresh_id,str(uuid4()),2,"close_review","")
assert closed["state"]=="CLOSED_REVIEWED" and closed["row_version"]==3
# Calendar reservations use the same durable, workspace-locked transaction.
# Synthetic provider only; no HTTP, credentials, or actual external effects.
class FakeCalendar:
    def __init__(self,fail=False): self.calls=0;self.fail=fail
    def create_event(self,key,generation,event):
        assert key==(owner,workspace) and generation=="synthetic-generation"
        self.calls+=1
        if self.fail: raise RuntimeError("synthetic ambiguous delivery")
        return event["id"]

calendar=CalendarHandoff()
calendar_id=str(uuid4())
tickets.create(workspace,owner,calendar_id,source,rev2,"Review revised policy deadline.","Operations","2027-01-05")
preview=calendar.preview(workspace,owner,calendar_id,1,"synthetic-generation")
fake=FakeCalendar()
assert calendar.receipt(workspace,owner,calendar_id) is None
must_reject(RequestNotFound,calendar.receipt,workspace,"other_synthetic_user",calendar_id)
must_reject(RequestConflict,calendar.execute,workspace,owner,calendar_id,1,"synthetic-generation","0"*64,fake)
def reserve():
    return CalendarHandoff().execute(workspace,owner,calendar_id,1,"synthetic-generation",preview["review_hash"],fake)
with ThreadPoolExecutor(max_workers=2) as pool:
    results=list(pool.map(lambda _:reserve(),range(2)))
assert fake.calls==1 and sorted(x["replayed"] for x in results)==[False,True]
assert CalendarHandoff().receipt(workspace,owner,calendar_id)["status"]=="CONFIRMED"
# A provider may succeed remotely before reporting an uncertain outcome.
uncertain_id=str(uuid4())
tickets.create(workspace,owner,uncertain_id,source,rev2,"Review revised retention deadline.","Operations","2027-01-06")
unknown=calendar.preview(workspace,owner,uncertain_id,1,"synthetic-generation")
failing=FakeCalendar(fail=True)
for replay in (False,True):
    response=CalendarHandoff().execute(workspace,owner,uncertain_id,1,"synthetic-generation",unknown["review_hash"],failing)
    assert response["status"]=="PENDING_UNKNOWN" and response["replayed"]==replay
assert failing.calls==1 and CalendarHandoff().receipt(workspace,owner,uncertain_id)["status"]=="PENDING_UNKNOWN"
print("Disposable PostgreSQL: Calendar owner scope, exact preview, concurrent reserve, confirmed receipt, ambiguous replay passed.")
# Gmail journal gate uses synthetic fixture only and deliberately tests the
# same durable PostgreSQL owner/workspace locking and reservation path.
from app.knowledge.gmail_reminders import GmailReminders, SyntheticGmailSession, VerifiedSelf
import time

gmail=GmailReminders()
gmail_ticket=str(uuid4())
tickets.create(workspace,owner,gmail_ticket,source,rev2,"Synthetic Gmail follow-up.","Operations","2027-01-07")
gmail_calls=[]
gmail_email="synthetic.fixture@gmail.com"
def gmail_transport(payload):
    gmail_calls.append(payload)
    return {"id":"synthetic-gmail-message"}
session=SyntheticGmailSession(VerifiedSelf(owner,workspace,"synthetic-subject",gmail_email,int(time.time())+600),gmail_transport)
gmail_preview=gmail.preview(workspace,owner,gmail_email,gmail_ticket,1,session)
assert gmail.receipt(workspace,owner,gmail_ticket) is None
must_reject(RequestNotFound,gmail.receipt,workspace,"other_synthetic_user",gmail_ticket)
must_reject(RequestConflict,gmail.confirm,workspace,owner,gmail_email,gmail_ticket,1,gmail_preview["review_id"],"0"*64,session)
def reserve_gmail():
    return GmailReminders().confirm(workspace,owner,gmail_email,gmail_ticket,1,gmail_preview["review_id"],gmail_preview["review_hash"],session)
with ThreadPoolExecutor(max_workers=2) as pool:
    results=list(pool.map(lambda _:reserve_gmail(),range(2)))
assert len(gmail_calls)==1 and sorted(x["replayed"] for x in results)==[False,True]
assert GmailReminders().receipt(workspace,owner,gmail_ticket)["status"]=="SYNTHETIC_ACCEPTED"
gmail_unknown_id=str(uuid4())
tickets.create(workspace,owner,gmail_unknown_id,source,rev2,"Synthetic unknown reminder.","Operations","2027-01-08")
unknown_calls=[]
def unknown_transport(payload):
    unknown_calls.append(payload)
    raise TimeoutError("Synthetic ambiguous submission.")
unknown_session=SyntheticGmailSession(VerifiedSelf(owner,workspace,"synthetic-subject",gmail_email,int(time.time())+600),unknown_transport)
unknown_review=gmail.preview(workspace,owner,gmail_email,gmail_unknown_id,1,unknown_session)
for replayed in (False,True):
    result=gmail.confirm(workspace,owner,gmail_email,gmail_unknown_id,1,unknown_review["review_id"],unknown_review["review_hash"],unknown_session)
    assert result["status"]=="PENDING_UNKNOWN" and result["replayed"] is replayed
assert len(unknown_calls)==1
assert GmailReminders().receipt(workspace,owner,gmail_unknown_id)["status"]=="PENDING_UNKNOWN"
print("Disposable PostgreSQL: Gmail synthetic exact review, isolation, concurrent reserve and uncertain replay passed.")

with get_db_connection() as conn:
    conn.execute("DELETE FROM documents WHERE workspace_id=? AND id=?",(workspace,source))
assert tickets.inspect(workspace,owner,fresh_id)["freshness"]=="source_unavailable"
print("Disposable PostgreSQL: owner scope, reopen, concurrency, replay, stale revision, explicit review and source deletion passed.")
