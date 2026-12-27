# Gmail OAuth account-link candidate (connection only)

This incremental review patch adds /authorize, /complete, /link, and
/disconnect under the existing owner-only Gmail reminder API. The optional
runtime is strictly disabled unless the dedicated environment flag is true
and an exact HTTPS callback URL and client configuration are present. Do not
enable on a live deployment before the remaining callback and identity
integration gates are verified.

The user must already have a verified app JWT with a verified Gmail email
claim and stable server-issued session ID. Missing either assertion results
in 403, not an inferred identity. Each authorization attempt is keyed by
exact owner, workspace, session ID and verified address. A fresh random
OAuth state, PKCE S256 verifier/challenge and OIDC nonce are valid for five
minutes and one use. Callback needs the same authenticated browser session.
The signed Google account subject is verified with a bounded RSA key cache
from the pinned official Google JWKS endpoint; exact app audience, issuer,
expiry and nonce, verified email and access-token at_hash are mandatory.
The signed subject is a candidate on first link; no unsigned user-supplied
subject is trusted. Owner explicitly reviews the verified address via a
second /link confirmation. Link is ephemeral, scoped to this session;
a future persistent linking contract must store and recheck the verified
Google subject, not infer it from email.

The app requires exactly gmail.send, openid and email identity scopes.
No inbox, metadata, compose, broad mailbox or refresh-token scope. The
runtime stores only short-lived online access token in process memory and
never returns a token, ID token, or verifier to browser. Disconnect removes
local state then requests revocation; failure is reported as unconfirmed.
Expiry/restart removes local access, not a guarantee of provider revocation.
No provider send API is implemented in this increment; send_available
remains false. The synthetic runtime never reports connected=true.

## Callback integration contract (not yet shipped)
- Register only the exact frontend HTTPS callback
  /gmail-reminders-callback.html in the Google OAuth client.
- From an authenticated explicit connect click, POST /authorize with
  {opt_in:true}; navigate to returned Google authorize URL.
- Callback page must clear code/state from URL immediately, have no analytics
  or external assets, and return them to the existing application in the
  same authenticated browser context (no localStorage/sessionStorage token
  or code retention, no wildcard postMessage, no bearer secrets in URL).
- Authenticated app POSTs bounded {state,code} to /complete, then displays
  returned verified email and link-review expiry. User explicitly reviews and
  POSTs {link_review_id,confirmed:true} to /link. Retry of exact confirmed
  link returns current status. On stale or mismatched state, start anew.
- Set CSP, no-referrer, disable third-party scripts on callback, and test
  cold-start/disconnect/session expiry and exact-origin messaging before
  enabling. The route adapter alone does not establish callback readiness.

## Tests and remaining limitations
All transport requests in tests go to local injected functions with synthetic
RSA keys, simulated clock, and synthetic JWT/token strings. No real account
or provider API was used. Runtime state and tokens are process-local, requiring
single instance/sticky owner session and re-consent on restart. For horizontal
scaling, use separately reviewed encrypted short-lived durable state; never
reuse this in-memory fixture as shared token storage. A first-link Google
subject must be explicitly confirmed by the owner; persistent account
mapping is intentionally not implemented. App JWT email_verified/sid claims
must be genuinely present and signed in deployed auth, not synthesized.
Google console 403 remains a blocker; do not bypass.

Primary sources:
- https://developers.google.com/identity/protocols/oauth2/web-server
- https://developers.google.com/identity/openid-connect/openid-connect
- https://developers.google.com/identity/openid-connect/reference
- https://developers.google.com/workspace/gmail/api/auth/scopes

## Policy hard stop (supersedes earlier provisional transport discussion)

This branch is synthetic-only. Even if the example environment flag and all
client fields are set, configured_link returns None. The default provider
transport raises instead of performing HTTP, and OAuthLink refuses
non-synthetic initialization. No consumer may use this review code as a live
Google connector.
