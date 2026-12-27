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
with get_db_connection() as conn:
    conn.execute("DELETE FROM documents WHERE workspace_id=? AND id=?",(workspace,source))
assert tickets.inspect(workspace,owner,fresh_id)["freshness"]=="source_unavailable"
print("Disposable PostgreSQL: owner scope, reopen, concurrency, replay, stale revision, explicit review and source deletion passed.")
