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
from app.knowledge.decision_register import DecisionRegister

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
# Decision records are human confirmation only and reference the exact closed review.
register=DecisionRegister()
assert register.review(workspace,owner,fresh_id)["row_version"]==3
decision_id=str(uuid4())
decision_args=(workspace,owner,decision_id,fresh_id,3,rev2,"HOLD",
               "Await independent assurance.","Ask Operations to confirm controls.",
               "Operations","2027-01-08")
def record_decision():
    return DecisionRegister().create_decision(*decision_args)
with ThreadPoolExecutor(max_workers=2) as pool:
    recorded=list(pool.map(lambda _:record_decision(),range(2)))
assert sorted(r["replayed"] for r in recorded)==[False,True]
assert DecisionRegister().list_decisions(workspace,owner)[0]["id"]==decision_id
assert register.inspect_decision(workspace,owner,decision_id)["freshness"]=="current"
must_reject(RequestNotFound,register.inspect_decision,workspace,"other_synthetic_user",decision_id)
must_reject(RequestConflict,register.create_decision,workspace,owner,str(uuid4()),*decision_args[3:])
# The integrated retrieval query must work in the production SQL dialect,
# apply source readiness before the candidate bound, and ignore corrupt cache
# entries. All data here is fabricated in this disposable fixture service.
failed_doc=store.add_document(workspace,"Synthetic unfinished import","failed.txt","text","Unfinished.",ingestion_status="FAILED")
ready_chunk="ready_"+uuid4().hex
failed_chunk="failed_"+uuid4().hex
store.add_chunks([
    {"id":ready_chunk,"workspace_id":workspace,"document_id":source,"chunk_index":0,"text":"Revised retention is 90 days."},
    {"id":failed_chunk,"workspace_id":workspace,"document_id":failed_doc,"chunk_index":0,"text":"Unfinished."},
])
store.set_chunk_embedding(workspace,ready_chunk,b"bad",512,"LOCAL_HASH_V1")
assert [r["id"] for r in store.get_retrieval_candidates(workspace)]==[ready_chunk]
assert "raw_content" not in store.get_retrieval_candidates(workspace)[0]
assert store.get_chunk_embeddings(workspace,[ready_chunk])=={}
store.set_chunk_embedding(workspace,ready_chunk,b"\0"*2048,512,"LOCAL_HASH_V1")
vectors=store.get_chunk_embeddings(workspace,[ready_chunk])
assert set(vectors)=={ready_chunk} and vectors[ready_chunk][0].shape==(512,)
print("Disposable PostgreSQL: readiness join, bounded metadata and candidate cache decoding passed.")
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
with get_db_connection() as conn:
    conn.execute("DELETE FROM documents WHERE workspace_id=? AND id=?",(workspace,source))
assert tickets.inspect(workspace,owner,fresh_id)["freshness"]=="source_unavailable"
assert register.inspect_decision(workspace,owner,decision_id)["freshness"]=="revisit_required"
print("Disposable PostgreSQL: decision record, replay, isolation and stale-source gates passed.")
print("Disposable PostgreSQL: owner scope, reopen, concurrency, replay, stale revision, explicit review and source deletion passed.")
