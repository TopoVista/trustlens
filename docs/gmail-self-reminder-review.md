# Gmail self-reminders (review-only candidate)

This adds an authenticated workspace-owner preview, confirmation, and receipt
contract for evidence requests. It has no live provider activation; its public
status remains disconnected/review-only, and production preview/confirmation
return 503. No OAuth console access, credential creation, Google HTTP or
message sends were performed. It deliberately cannot send to collaborators,
read the inbox, or send autonomously.

Synthetic tests inject a bounded per-session mock transport and independently
signature-checked OIDC identity, restricted to the owner's matched
independently verified gmail.com self-email and expected Google subject.
The existing authenticated app JWT subject/workspace remain authoritative.
The optional grant permits only gmail.send plus openid and email identity;
the identity scopes do not permit inbox reads. Never derive a Google subject
from the app JWT email or a client-supplied claim. A true account link needs
a separate opt-in OAuth state/PKCE/nonce lifecycle plus a trusted existing
Google-subject binding and fresh Google JWKS. The fixture key is generated
locally and must never be deployed for Google verification.

Preview requires explicit opt-in, current ticket version and fresh source.
The single-recipient plain-text reminder omits evidence, person names, source
titles and question text; no claims or source content leave TrustLens.
The user must explicitly confirm the exact digest and random review ID
before five minutes. A per-ticket durable receipt is reserved before mock
submission; ambiguous outcomes remain unknown and non-retryable. A fresh
review cannot trigger another reminder for the same ticket. The journal
stores only the ticket reference, request version, review digest, outcome
and synthetic receipt ID. Provider message acceptance is not delivery.
There is no retry, queue, multi-recipient endpoint, or arbitrary message body.

The additive schema is portable via the repository's existing SQLite /
PostgreSQL transaction layer, and the existing disposable PostgreSQL CI
checker adds concurrent synthetic reservations, owner scope and ambiguous
outcome cases. PostgreSQL must be actually verified by CI; local SQLite
tests do not establish production readiness.

Official references:
- https://developers.google.com/workspace/gmail/api/auth/scopes
- https://developers.google.com/workspace/gmail/api/guides/sending
- https://developers.google.com/identity/openid-connect/openid-connect
- https://developers.google.com/identity/protocols/oauth2/web-server

Release blocker: genuine Google connection is disabled until a reviewed
identity binding, PKCE/nonce lifecycle, fresh key rotation/cache, isolated
token/session handling, proper OAuth consent and safe provider adapter can
be verified. Google console 403 is not bypassed. Do not enable on a live
deployment based on this review candidate.
