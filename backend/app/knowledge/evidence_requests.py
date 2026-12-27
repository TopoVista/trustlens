"""Private, owner-scoped source follow-ups with revision and replay checks."""
import hashlib
import json
from contextlib import contextmanager
from app.knowledge.db import get_db_connection, using_postgres

MAX_SOURCE_BYTES = 2_000_000

class RequestNotFound(Exception):
    pass

class RequestConflict(Exception):
    pass

def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()

def _public(row):
    return {k: row[k] for k in ("id","workspace_id","source_id","source_revision","question","owner_label","due_date","state","reply_summary","row_version","created_at","updated_at")}

class EvidenceRequests:
    def __init__(self, db_path=None):
        self.db_path = db_path

    @contextmanager
    def _transaction(self, workspace, owner, write=False):
        conn = get_db_connection(self.db_path)
        try:
            with conn:
                # Serialize updates within a workspace and lock the source row
                # before accepting evidence on a revision. SQLite serializes
                # writers using BEGIN IMMEDIATE; PostgreSQL locks per workspace.
                if write and not using_postgres():
                    conn.execute("BEGIN IMMEDIATE")
                lock = " FOR UPDATE" if write and using_postgres() else ""
                row = conn.execute(
                    "SELECT id FROM workspaces WHERE id = ? AND owner_user_id = ?" + lock,
                    (workspace, owner),
                ).fetchone()
                if not row:
                    raise RequestNotFound()
                yield conn
        finally:
            # SQLite's context manager does not close; PostgreSQL does.
            if not using_postgres():
                conn.close()

    def _source(self, conn, workspace, source_id, write=False):
        lock = " FOR UPDATE" if write and using_postgres() else ""
        row = conn.execute(
            "SELECT id, title, file_type, authority_level, metadata_json, raw_content, content_hash, ingestion_status "
            "FROM documents WHERE workspace_id = ? AND id = ?" + lock,
            (workspace, source_id),
        ).fetchone()
        if not row or row["ingestion_status"] != "READY" or not isinstance(row["raw_content"], str):
            raise RequestNotFound()
        if len(row["raw_content"].encode("utf-8")) > MAX_SOURCE_BYTES:
            raise RequestConflict("This source exceeds the bounded revision-check limit.")
        # All captured source fields, including exact text, contribute to the
        # revision; only the digest is stored with the request.
        return {"source_id":source_id,"revision":_digest(dict(row))}

    def revision(self, workspace, owner, source_id):
        with self._transaction(workspace, owner) as conn:
            return self._source(conn, workspace, source_id)

    def list(self, workspace, owner):
        with self._transaction(workspace, owner) as conn:
            rows=conn.execute("SELECT * FROM evidence_requests WHERE workspace_id = ? ORDER BY created_at DESC, id DESC LIMIT 50",(workspace,)).fetchall()
            return [_public(row) for row in rows]

    def _ticket(self, conn, workspace, ticket_id):
        row=conn.execute("SELECT * FROM evidence_requests WHERE workspace_id = ? AND id = ?",(workspace,ticket_id)).fetchone()
        if row is None:
            raise RequestNotFound()
        return row

    def inspect(self, workspace, owner, ticket_id):
        with self._transaction(workspace, owner) as conn:
            row=self._ticket(conn,workspace,ticket_id)
            try:
                current=self._source(conn,workspace,row["source_id"])["revision"]
                freshness="current" if current==row["source_revision"] else "stale"
            except RequestNotFound:
                freshness="source_unavailable"
            except RequestConflict:
                freshness="unverified"
            return {**_public(row),"freshness":freshness}

    def create(self, workspace, owner, ticket_id, source_id, expected_revision, question, owner_label, due_date):
        payload=[workspace,source_id,expected_revision,question,owner_label,due_date]
        request_hash=_digest(payload)
        with self._transaction(workspace,owner,write=True) as conn:
            # Same UUID and payload are a retry, not a second request. A UUID
            # already taken by another workspace must not reveal its details.
            previous=conn.execute("SELECT * FROM evidence_requests WHERE workspace_id = ? AND id = ?",(workspace,ticket_id)).fetchone()
            if previous:
                if previous["create_hash"] != request_hash:
                    raise RequestConflict("Request ID already used with different fields.")
                return {**_public(previous),"replayed":True}
            current=self._source(conn,workspace,source_id,write=True)
            if current["revision"] != expected_revision:
                raise RequestConflict("Source revision changed. Review the current source first.")
            # Cross-workspace UUID collision returns generic conflict, not any
            # other tenant's content. Both SQLite and PostgreSQL support this.
            row=conn.execute(
                "INSERT INTO evidence_requests (id,workspace_id,source_id,source_revision,question,owner_label,due_date,state,create_hash) "
                "VALUES (?,?,?,?,?,?,?,'OPEN',?) ON CONFLICT (id) DO NOTHING RETURNING *",
                (ticket_id,workspace,source_id,expected_revision,question,owner_label,due_date,request_hash),
            ).fetchone()
            if row is None:
                raise RequestConflict("Request ID unavailable. Generate a new ID.")
            return {**_public(row),"replayed":False}

    def transition(self, workspace, owner, ticket_id, operation_id, version, action, summary):
        payload_hash=_digest([version,action,summary])
        with self._transaction(workspace,owner,write=True) as conn:
            row=self._ticket(conn,workspace,ticket_id)
            op=conn.execute("SELECT request_hash,resulting_version FROM evidence_request_ops WHERE ticket_id=? AND operation_id=?",(ticket_id,operation_id)).fetchone()
            if op:
                if op["request_hash"] != payload_hash:
                    raise RequestConflict("Operation ID already used with different fields.")
                return {**_public(row),"replayed":True,"operation_version":op["resulting_version"]}
            if row["row_version"] != version:
                raise RequestConflict("Request changed. Refresh before continuing.")
            try:
                current=self._source(conn,workspace,row["source_id"],write=True)["revision"]
            except RequestNotFound:
                raise RequestConflict("The source is no longer available. No evidence update was recorded.") from None
            if current != row["source_revision"]:
                raise RequestConflict("Source revision changed. Create a new request for the current source.")
            allowed={"record_reply":("OPEN","REPLY_RECORDED"),"close_review":("REPLY_RECORDED","CLOSED_REVIEWED")}
            if action not in allowed or row["state"] != allowed[action][0]:
                raise RequestConflict("Invalid request transition.")
            if action=="record_reply" and (not summary or len(summary.strip())<10):
                raise RequestConflict("Enter a substantive reply summary.")
            if action=="close_review" and summary:
                raise RequestConflict("Close review does not change the candidate reply.")
            new_summary=summary if action=="record_reply" else row["reply_summary"]
            updated=conn.execute(
                "UPDATE evidence_requests SET state=?,reply_summary=?,row_version=row_version+1,updated_at=CURRENT_TIMESTAMP "
                "WHERE id=? AND workspace_id=? AND row_version=? RETURNING *",
                (allowed[action][1],new_summary,ticket_id,workspace,version),
            ).fetchone()
            if updated is None:
                raise RequestConflict("Request changed. Refresh before continuing.")
            conn.execute("INSERT INTO evidence_request_ops (ticket_id,operation_id,request_hash,resulting_version) VALUES (?,?,?,?)",
                         (ticket_id,operation_id,payload_hash,updated["row_version"]))
            return {**_public(updated),"replayed":False,"operation_version":updated["row_version"]}
