# Workspace MCP self-action protocol review (synthetic only)

This additive review fixture is **not a connected Google provider**. It has no HTTP implementation, tokens, OAuth grant, route, background job or model-accessible write tool. It does not change current Calendar/Gmail behavior or the separate draft #24.

## Supported review contracts

- Gmail: one generic self-reminder, using only the verified self identity; no attachments, inbox permissions, recipient selection, threads or evidence text. Future provider scope: `https://www.googleapis.com/auth/gmail.send.self`.
- Calendar: one generic private review block on the primary calendar, explicit local time and IANA zone, no guests, attachments, meeting creation, or notifications. Google documents `https://www.googleapis.com/auth/calendar.events` for this MCP tool, not `calendar.events.owned`. Do not silently expand an existing owned-only grant; obtaining a new grant is a separate product/security decision.
- Require a verified short-lived identity with exact service scopes plus OIDC identity. The fixture identity is deliberately not a real OAuth identity. A fresh owner/session/workspace/source-version match and exact review digest are required before each operation.
- The protocol builds a request for the official primary service endpoint, with stateless form capability metadata and matching RPC ID. An elicitation result may be shown as inert text by a trusted host; only one-call approval, denial or cancellation is allowed. Server confirmation must match the exact reviewed tool arguments and opaque state. This prototype supports a single form round and stops on a subsequent or unsupported prompt rather than trying to automate confirmation. Ambiguous responses or dropped transport go to uncertain; no retry or fallback endpoint. A complete response remains unverified until a future product-specific receipt validator.
- No provider output ID is retained. This avoids creating a new durable provider data store before disconnect/revocation purge and retention checks are implemented.

## Configuration and activation blockers

Do not configure or enable a live provider from this draft. Proposed server-only configuration names for a separately reviewed integration are `TRUSTLENS_WORKSPACE_MCP_ENABLED` (default false), `TRUSTLENS_WORKSPACE_MCP_CLIENT_ID`, `TRUSTLENS_WORKSPACE_MCP_CLIENT_SECRET`, `TRUSTLENS_WORKSPACE_MCP_REDIRECT_URI`. These are not read by this fixture; there is no live callback. A proposed same-origin authenticated browser completion page is `/settings/google-workspace/callback`, which must be created and pinned to an allowlisted registered HTTPS URL before authorizing. Draft #24 already has synthetic workspace-scoped POST authorize/complete/link/disconnect paths; do not mistake them for a live browser callback. Real tokens must stay in the server trust boundary; never use these env names as a reason to add credentials now.
 
Before enabling: deploy a trusted first-party callback with state, PKCE, nonce, issuer/audience and verified owner-linked identity; separate explicit scope consent; secure secret transfer; no unattended refresh grant initially; durable owner-scoped reservation/audit tombstone before any send; explicit second confirmation UI; bounded HTTPS response parser including documented response framing; validated receipt status; revoke and purge provider-derived information; cost and quota guard; real consent and only separately reviewed synthetic-to-live release. Scope mismatch or consent failure must remain unavailable. No provider bypass or direct REST fallback.

## Official references

- https://developers.google.com/workspace/guides/configure-mcp-servers
- https://developers.google.com/workspace/guides/mcp-elicitation
- https://developers.google.com/workspace/calendar/api/v3/reference/mcp/tools_list/create_event
- https://developers.google.com/workspace/gmail/api/reference/mcp/tools_list/send_message
- https://developers.google.com/workspace/guides/quota-usage-tiers
- https://workspace.google.com/terms/ai-tools/

Run local fixtures with `PYTHONPATH=backend python -m unittest discover -s tests -p test_workspace_mcp_review.py`. They require no network or third-party packages.
