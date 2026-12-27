"""Owner-bound synthetic integration of review protocol with durable reservations."""
import threading
import time
from app.knowledge.evidence_requests import EvidenceRequests, RequestConflict
from app.knowledge.workspace_mcp_review import SyntheticRun,self_reminder,private_review_event,Unavailable

class MCPReviewJournal(EvidenceRequests):
    def _fresh(self,conn,workspace,ticket_id,version):
        row=self._ticket(conn,workspace,ticket_id)
        if row["row_version"]!=version or row["state"]!="OPEN":
            raise RequestConflict("Request changed or is not open.")
        current=self._source(conn,workspace,row["source_id"],write=True)["revision"]
        if current!=row["source_revision"]:
            raise RequestConflict("Source revision changed.")
        return f'{version}:{current}'

    def fresh(self,workspace,owner,ticket_id,version):
        with self._transaction(workspace,owner,write=True) as conn:
            return self._fresh(conn,workspace,ticket_id,version)

    def reserve(self,workspace,owner,ticket,version,service,revision,digest):
        with self._transaction(workspace,owner,write=True) as conn:
            if self._fresh(conn,workspace,ticket,version)!=revision:
                raise RequestConflict("Review expired.")
            row=conn.execute("INSERT INTO workspace_mcp_reservations "
                "(ticket_id, service, owner_user_id, request_version, intent_digest, status) "
                "VALUES (?,?,?,?,?,'reserved') ON CONFLICT(ticket_id,service) DO NOTHING RETURNING ticket_id",
                (ticket,service,owner,version,digest)).fetchone()
            if not row:raise RequestConflict("An action was previously reserved; no repeat is permitted.")

    def finish(self,workspace,owner,ticket,service,digest,status):
        if status not in {"awaiting_human","uncertain","completed_unverified","provider_error"}:
            raise Unavailable("Invalid receipt state")
        with self._transaction(workspace,owner,write=True) as conn:
            self._ticket(conn,workspace,ticket)
            row=conn.execute("UPDATE workspace_mcp_reservations SET status=? WHERE ticket_id=? AND service=? "
                "AND owner_user_id=? AND intent_digest=? AND status IN ('reserved','awaiting_human') RETURNING ticket_id",
                (status,ticket,service,owner,digest)).fetchone()
            if not row:raise RequestConflict("Reservation no longer valid.")

    def receipt(self,workspace,owner,ticket,service):
        with self._transaction(workspace,owner) as conn:
            self._ticket(conn,workspace,ticket)
            row=conn.execute("SELECT request_version,status FROM workspace_mcp_reservations WHERE ticket_id=? "
                "AND service=? AND owner_user_id=?",(ticket,service,owner)).fetchone()
            return dict(row) if row else None

    def purge(self,workspace,owner,service):
        # Provider-derived digest is purged; a local replay tombstone remains.
        with self._transaction(workspace,owner,write=True) as conn:
            conn.execute("UPDATE workspace_mcp_reservations SET intent_digest=NULL,status="
                "CASE WHEN status IN ('reserved','awaiting_human') THEN 'uncertain' ELSE status END "
                "WHERE owner_user_id=? AND service=? AND ticket_id IN "
                "(SELECT id FROM evidence_requests WHERE workspace_id=?)",(owner,service,workspace))

class SyntheticWorkspaceIntegration:
    def __init__(self,oauth,fixture_transport,now=time.time):
        self.oauth,self.transport,self.now=oauth,fixture_transport,now
        self.runs={}
        self.lock=threading.RLock()

    def preview(self,key,service,journal,ticket,version,start=None,end=None,zone=None):
        with self.lock:
            if service not in {"gmail","calendar"}:raise Unavailable("Unsupported service")
            i=self.oauth.identity(key,service)
            rev=journal.fresh(key[1],key[0],ticket,version)
            intent=self_reminder(i,rev,self.now()) if service=="gmail" else private_review_event(i,rev,start,end,zone,self.now())
            k=(*key,service,ticket)
            if journal.receipt(key[1],key[0],ticket,service):raise Unavailable("Already reserved; inspect receipt")
            if len(self.runs)>=100 and k not in self.runs:raise Unavailable("Too many pending reviews")
            self.runs[k]=SyntheticRun(intent,i,self.now())
            import json
            return {"action":json.loads(intent.arguments_json),"review_digest":intent.digest,"synthetic":True}

    def _view(self,r):
        return {"state":r.state,"synthetic":True,**({"form":r.prompt,"form_digest":r.prompt_digest()}
            if r.state=="awaiting_human" else {})}

    def confirm(self,key,service,journal,ticket,version,digest):
        with self.lock:
            k=(*key,service,ticket)
            r=self.runs.get(k)
            if not r:raise Unavailable("Preview required")
            i=self.oauth.identity(key,service)
            rev=journal.fresh(key[1],key[0],ticket,version)
            endpoint,payload=r.initial(i,rev,self.now(),digest)
            # Durable reservation before the only possible fixture transport call.
            journal.reserve(key[1],key[0],ticket,version,service,rev,digest)
            try:r.ingest(self.transport(endpoint,payload))
            except Exception:r.uncertain()
            journal.finish(key[1],key[0],ticket,service,digest,r.state)
            return self._view(r)

    def respond(self,key,service,journal,ticket,version,form_digest,choice):
        with self.lock:
            r=self.runs.get((*key,service,ticket))
            if not r:raise Unavailable("Provider review unavailable or process restarted")
            i=self.oauth.identity(key,service)
            rev=journal.fresh(key[1],key[0],ticket,version)
            # check durable receipt and original revision before any continuation.
            receipt=journal.receipt(key[1],key[0],ticket,service)
            if not receipt or receipt["status"]!="awaiting_human" or receipt["request_version"]!=version:
                raise Unavailable("Reservation no longer available")
            endpoint,payload=r.continue_review(i,rev,self.now(),form_digest,choice)
            try:r.ingest(self.transport(endpoint,payload))
            except Exception:r.uncertain()
            journal.finish(key[1],key[0],ticket,service,r.intent.digest,r.state)
            return self._view(r)

    def disconnect(self,key,service,journal):
        with self.lock:
            for k in list(self.runs):
                if k[:4]==(*key,service):self.runs.pop(k)
            result=self.oauth.disconnect(key,service)
            journal.purge(key[1],key[0],service)
            return result
