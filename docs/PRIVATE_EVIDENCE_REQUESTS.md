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
