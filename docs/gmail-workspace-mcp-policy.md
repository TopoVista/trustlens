# Gmail self-reminder transport policy review (27 December 2026)

Official Google Workspace usage guide states that external agentic access
must move to Google's Workspace MCP or gwscli from 1 February 2027.
The December 21 Workspace AI Tools Addendum defines agents as supervised
or autonomous workflows and requires MCP for AI-driven Workspace tools.
A reviewed human click is an important approval boundary, but not a
documented exemption for a supervised AI workflow. This externally available
TrustLens project has no administrator-certified internal-use exception.
Do not relabel the same AI workflow as a human-only REST client to evade
that requirement. The provisional direct REST/OAuth implementation remains
hard-disabled; no real account connection or send is present in this branch.

## Narrow migration (not enabled by this draft)
- Use only the Google's documented Gmail MCP send_message tool, with the
  narrower gmail.send.self scope (https://www.googleapis.com/auth/gmail.send.self)
  plus minimal OIDC identity only if needed to bind the signed Google
  account. Never request gmail.readonly, gmail.compose, gmail.modify or
  full mailbox access to implement a self reminder. Verify that the exact
  scope is available in the authorized project consent UI before release.
- Use the primary Gmail MCP endpoint /mcp/v1. Restrict to a deterministic,
  individually reviewed message to the verified signed-in account; no
  cc/bcc, draft, thread lookup, attachment, forwarding or arbitrary email.
  The MCP tool returns message identity, not evidence of delivery.
- Google documents that self-only sends usually require no server
  elicitation by default, but policy is dynamic. Support form elicitation
  for any input_required response: show Google's exact approval question
  and allowed choices to an authenticated human without model control;
  send an identical tool call and opaque requestState only on explicit
  allow-once. Decline, timeout, unsupported challenge or unknown result
  fails closed. Never auto-allow, select always-allow, or retry by sending
  a fresh request on an ambiguous outcome.
- Preserve local approval, source version and one-ticket durable reservation.
  Do not retain provider-derived message IDs, addresses, or technical
  information past disconnect/revocation. Before enabling real transport,
  implement and test data deletion and bounded retention (Google technical
  information max 30 days). A local non-provider-derived tombstone may
  prevent replay without retaining message metadata; review this contract
  against Google user-data policies. No live provider data exists in this
  candidate.
- Enable the Gmail API and Gmail MCP server in the same authorized Cloud
  project and configure the OAuth client as an AI-powered agent. Stay on
  Standard Tier with no billing account and enforce app-level budgets below
  the published 5,000 daily calls per project/product; no paid fallback.
  Google quota rules can change. OAuth consent/verification is separately
  required. Do not enable live access or submit real calls in this PR.

Sources (official):
- https://workspace.google.com/terms/ai-tools/
- https://developers.google.com/workspace/guides/quota-usage-tiers
- https://developers.google.com/workspace/guides/mcp-elicitation
- https://developers.google.com/workspace/gmail/api/reference/mcp/tools_list/send_message
- https://developers.google.com/workspace/gmail/api/guides/configure-mcp-server
