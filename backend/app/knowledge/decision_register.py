"""Append-only, human-recorded decisions bound to reviewed evidence requests."""
from app.knowledge.evidence_requests import (
    EvidenceRequests,
    RequestConflict,
    RequestNotFound,
    _digest,
)

_FIELDS = (
    "id", "workspace_id", "ticket_id", "request_version", "source_id",
    "source_revision", "outcome", "rationale", "next_action", "responsible_label",
    "review_date", "created_at",
)


def _record(row):
    return {key: row[key] for key in _FIELDS}


class DecisionRegister(EvidenceRequests):
    """Reuse the existing owner-scoped transaction and source revision check."""

    def list_decisions(self, workspace, owner):
        with self._transaction(workspace, owner) as conn:
            rows = conn.execute(
                "SELECT * FROM decision_records WHERE workspace_id=? "
                "ORDER BY created_at DESC,id DESC LIMIT 50", (workspace,),
            ).fetchall()
            return [_record(row) for row in rows]

    def _current(self, conn, workspace, ticket_id, *, write=False):
        row = self._ticket(conn, workspace, ticket_id)
        if row["state"] != "CLOSED_REVIEWED":
            raise RequestConflict("Close the evidence review before recording a decision.")
        try:
            revision = self._source(conn, workspace, row["source_id"], write=write)["revision"]
        except RequestNotFound:
            raise RequestConflict("Source unavailable. Review new evidence first.") from None
        if revision != row["source_revision"]:
            raise RequestConflict("Source changed. Create a new evidence request and review it.")
        return row

    def review(self, workspace, owner, ticket_id):
        with self._transaction(workspace, owner) as conn:
            row = self._current(conn, workspace, ticket_id)
            previous = conn.execute(
                "SELECT id FROM decision_records WHERE workspace_id=? AND ticket_id=?",
                (workspace, ticket_id),
            ).fetchone()
            if previous:
                raise RequestConflict("This review already has a decision. Open a new review to revisit it.")
            return {key: row[key] for key in (
                "id", "source_id", "source_revision", "row_version", "question", "reply_summary",
            )}

    def create_decision(self, workspace, owner, record_id, ticket_id, version,
                        revision, outcome, rationale, next_action, responsible_label, review_date):
        fingerprint = _digest([workspace, ticket_id, version, revision, outcome,
                               rationale, next_action, responsible_label, review_date])
        with self._transaction(workspace, owner, write=True) as conn:
            old = conn.execute(
                "SELECT * FROM decision_records WHERE workspace_id=? AND id=?",
                (workspace, record_id),
            ).fetchone()
            if old:
                if old["create_hash"] != fingerprint:
                    raise RequestConflict("Decision ID already used with different fields.")
                return {**_record(old), "replayed": True}
            row = self._current(conn, workspace, ticket_id, write=True)
            if row["row_version"] != version or row["source_revision"] != revision:
                raise RequestConflict("Evidence review changed. Reopen and review it.")
            inserted = conn.execute(
                "INSERT INTO decision_records (id,workspace_id,ticket_id,request_version,"
                "source_id,source_revision,outcome,rationale,next_action,responsible_label,"
                "review_date,create_hash) VALUES (?,?,?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT DO NOTHING RETURNING *",
                (record_id, workspace, ticket_id, version, row["source_id"], revision,
                 outcome, rationale, next_action, responsible_label, review_date, fingerprint),
            ).fetchone()
            if not inserted:
                raise RequestConflict("Decision already recorded or ID unavailable. Refresh the register.")
            return {**_record(inserted), "replayed": False}

    def inspect_decision(self, workspace, owner, record_id):
        with self._transaction(workspace, owner) as conn:
            row = conn.execute(
                "SELECT * FROM decision_records WHERE workspace_id=? AND id=?",
                (workspace, record_id),
            ).fetchone()
            if not row:
                raise RequestNotFound()
            try:
                ticket = self._current(conn, workspace, row["ticket_id"])
                freshness = ("current" if ticket["row_version"] == row["request_version"]
                             and ticket["source_revision"] == row["source_revision"] else "stale")
            except (RequestNotFound, RequestConflict):
                freshness = "revisit_required"
            return {**_record(row), "freshness": freshness}
