# Private evidence requests (review candidate)

Private Documents now has a request queue that survives browser refresh and
reopening the same workspace database. It uses the existing authenticated
owner-only workspace boundary, with no new roles, external mail or sharing.

1. Select a READY source and explicitly check its revision. Server computes
   SHA-256 over the selected document row's exact text and revision-relevant
   fields. Only the source ID and digest are retained with the request.
2. Save a question, owner label (not a recipient), and optional due date.
3. Reopen the record and record an unverified reply summary, then explicitly
   close the review record. This is **not** an approval, source ingestion,
   query outcome, calendar action, invitation, or provider-authority claim.
4. Missing/changed source, incompatible state, and stale row versions block
   new transitions. Identical request/operation IDs with matching payload
   return the existing result rather than duplicate the operation; mismatched
   payloads fail closed. PostgreSQL uses row locks and SQLite serializes
   writes in a transaction. All operations are scoped to authenticated owner
   and workspace, not a client-supplied identity.
5. Export a selected request record as private metadata and its unverified
   summary; no source corpus is copied. The list currently displays the latest
   50 records. The local review proof uses SQLite, while the disposable
   PostgreSQL CI gate checks repository transactions on a real server. SQLite is temporary on
   free Render; managed Postgres must be configured and tested before claiming
   restart durability or shared-team operation. No data migration is included.

The local browser test uses a disposable database and synthetic documents.
The source revision is proof of one selected source's exact captured fields,
not a signed or complete decision/retrieval receipt. A newly added different
document could change a business decision and requires a new human review.

## Follow-up agenda

The private request list groups the loaded records by open, awaiting human
review, overdue, due today through six days ahead, and closed. Date filters
overlap deliberately; they are not a complete inventory, as the API returns the
latest 50 records only. Unknown/undated records are never counted as overdue.
Before any calendar export, the user must explicitly confirm the selected
tentative all-day reminder. A fresh authenticated inspection must still match
the original workspace, selected request, source ID and exact revision, row
version, state and due date. The export contains a fixed generic title, request
UUID and date, with no source text, question, owner label or reply. There is no
external calendar write or automated action; manually importing the file is
optional and an already-imported event does not update itself.
