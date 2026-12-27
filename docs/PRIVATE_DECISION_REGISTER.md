# Private decision register

A closed evidence request records a reviewed but **unverified** reply. The
register turns that review into a human decision (Proceed, Hold, Stop) with
rationale, a concrete next action, responsible-team label and review date.
It is available in the authenticated Sources workspace below Requests.
Refresh after closing an evidence request, select it, check the revision,
review the decision, and explicitly confirm.

The API is owner-scoped. It requires an actual closed request and checks its
row version and exact current source digest inside the write transaction.
A repeated identical ID returns the original record; a different payload
or a second decision for the same review is rejected. Records are append-only.
Opening a historic decision rechecks source and review freshness. Revisiting
a decision requires a new evidence request. List results are bounded to the
latest 50; freshness is not claimed until opening a record.

A human decision is not proof of correctness or a release authorization.
This feature does not send email, invite users, schedule calendar events,
authorize external execution or write to third-party systems. Team labels
do not confer permissions. It uses the existing private database and reports
when the configured SQLite store is temporary; it is not multi-user collaboration.
