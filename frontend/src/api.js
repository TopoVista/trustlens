// Vite replaces VITE_API_URL while building the bundle. Never hard-code a
// production backend here: Vercel preview and production builds must point at
// the endpoint configured for that deployment.
const API_BASE = (import.meta.env.VITE_API_URL || "http://localhost:8000")
  .trim()
  .replace(/\/+$/, "");

let currentUserId = null;
let currentTokenGetter = null;

/**
 * Configure active authenticated user context for API requests.
 */
export function setAuthContext(userId, tokenGetter = null) {
  currentUserId = userId;
  currentTokenGetter = tokenGetter;
}

async function buildHeaders(customHeaders = {}) {
  const headers = { ...customHeaders };
  if (currentUserId) {
    headers["x-user-id"] = currentUserId;
  }
  if (currentTokenGetter && typeof currentTokenGetter === "function") {
    try {
      const token = await currentTokenGetter();
      if (token) headers["Authorization"] = `Bearer ${token}`;
    } catch {}
  }
  return headers;
}

// --- Knowledge Intelligence Workspace APIs (Per-User Hard Disk Isolation) ---

export async function getUserStorageInfo() {
  const headers = await buildHeaders();
  const res = await fetch(`${API_BASE}/api/me/storage`, { headers });
  if (!res.ok) throw new Error("Failed to fetch user storage metrics");
  return res.json();
}

export async function listWorkspaces() {
  const headers = await buildHeaders();
  const res = await fetch(`${API_BASE}/api/workspaces`, { headers });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try { detail = (await res.json()).detail || detail; } catch {}
    throw new Error(`Failed to fetch workspaces: ${detail}`);
  }
  return res.json();
}

export async function createWorkspace(name, description = "") {
  const headers = await buildHeaders({ "Content-Type": "application/json" });
  const res = await fetch(`${API_BASE}/api/workspaces`, {
    method: "POST",
    headers,
    body: JSON.stringify({ name, description }),
  });
  if (!res.ok) throw new Error("Failed to create workspace");
  return res.json();
}

export async function getWorkspaceHealth(workspaceId) {
  const headers = await buildHeaders();
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/health`, { headers });
  if (!res.ok) throw new Error("Failed to fetch workspace health");
  return res.json();
}

export async function getWorkspaceDiscoveries(workspaceId) {
  const headers = await buildHeaders();
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/discoveries`, { headers });
  if (!res.ok) throw new Error("Failed to fetch discoveries");
  return res.json();
}

export async function uploadDocument(workspaceId, { title, filename, raw_content, file_type = "text", authority_level = "HIGH" }) {
  const headers = await buildHeaders({ "Content-Type": "application/json" });
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/documents`, {
    method: "POST",
    headers,
    body: JSON.stringify({
      title,
      filename: filename || `${title.toLowerCase().replace(/\s+/g, "_")}.txt`,
      raw_content,
      file_type,
      authority_level,
    }),
  });
  if (!res.ok) {
    let msg = "Failed to ingest document";
    try { const j = await res.json(); msg = j.detail || msg; } catch {}
    throw new Error(msg);
  }
  return res.json();
}

export async function getWorkspaceDocuments(workspaceId) {
  const headers = await buildHeaders();
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/documents`, { headers });
  if (!res.ok) throw new Error("Failed to fetch documents");
  return res.json();
}

export async function getWorkspaceClaims(workspaceId) {
  const headers = await buildHeaders();
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/claims`, { headers });
  if (!res.ok) throw new Error("Failed to fetch claims");
  return res.json();
}

export async function getWorkspaceEntities(workspaceId) {
  const headers = await buildHeaders();
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/entities`, { headers });
  if (!res.ok) throw new Error("Failed to fetch entities");
  return res.json();
}

export async function getWorkspaceGraph(workspaceId, options = {}) {
  const headers = await buildHeaders();
  const params = new URLSearchParams();
  if (options.mode) params.set('mode', options.mode);
  if (options.minConfidence !== undefined) params.set('min_confidence', String(options.minConfidence));
  if (options.documentId) params.set('document_id', options.documentId);
  if (options.limit) params.set('limit', String(options.limit));
  const suffix = params.toString() ? `?${params}` : '';
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/graph${suffix}`, { headers });
  if (!res.ok) throw new Error('Failed to fetch workspace graph');
  return res.json();
}

export async function getWorkspaceGraphNode(workspaceId, nodeId) {
  const headers = await buildHeaders();
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/graph/nodes/${encodeURIComponent(nodeId)}`, { headers });
  if (!res.ok) throw new Error('Failed to fetch graph node details');
  return res.json();
}

export async function getWorkspaceGraphPath(workspaceId, source, target) {
  const headers = await buildHeaders();
  const params = new URLSearchParams({ source, target });
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/graph/path?${params}`, { headers });
  if (!res.ok) throw new Error('Failed to find a reasoning path');
  return res.json();
}

export async function getWorkspaceTimeline(workspaceId) {
  const headers = await buildHeaders();
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/timeline`, { headers });
  if (!res.ok) throw new Error("Failed to fetch timeline");
  return res.json();
}

export async function getWorkspaceRules(workspaceId) {
  const headers = await buildHeaders();
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/rules`, { headers });
  if (!res.ok) throw new Error("Failed to fetch rules");
  return res.json();
}

export async function addWorkspaceRule(workspaceId, { rule_type, rule_key, rule_value }) {
  const headers = await buildHeaders({ "Content-Type": "application/json" });
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/rules`, {
    method: "POST",
    headers,
    body: JSON.stringify({ rule_type, rule_key, rule_value }),
  });
  if (!res.ok) throw new Error("Failed to add semantic rule");
  return res.json();
}

export async function queryKnowledge(workspaceId, query) {
  const headers = await buildHeaders({ "Content-Type": "application/json" });
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/query-local`, {
    method: "POST",
    headers,
    body: JSON.stringify({ query }),
  });
  if (!res.ok) {
    let msg = "Query execution failed";
    try { const j = await res.json(); msg = j.detail || msg; } catch {}
    throw new Error(msg);
  }
  const result = await res.json();
  if (result.retrieval_mode !== "LOCAL_HASH_V1") throw new Error("Provider-free review was not confirmed by the server.");
  return result;
}

/**
 * Run a workspace query over a POST-based SSE stream. Status messages are
 * transient pipeline updates; the final `result` event is the normal answer
 * contract consumed by the rest of the UI.
 */
export async function queryKnowledgeStream(workspaceId, query, onStatus = () => {}) {
  const headers = await buildHeaders({
    "Content-Type": "application/json",
    "Accept": "text/event-stream",
  });
  const res = await fetch(`${API_BASE}/api/workspaces/${workspaceId}/query-local/stream`, {
    method: "POST",
    headers,
    body: JSON.stringify({ query }),
  });
  if (res.status === 404) {
    // Never fall back to the older provider-capable route.
    throw new Error("Provider-free review is unavailable on this server version. Try again after the update.");
  }
  if (!res.ok || !res.body) {
    let msg = "Query stream failed";
    try { const body = await res.json(); msg = body.detail || msg; } catch {}
    throw new Error(msg);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let result = null;

  const consumeEvent = (block) => {
    const lines = block.split("\n");
    const event = lines.find((line) => line.startsWith("event:"))?.slice(6).trim() || "message";
    const data = lines
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice(5).trim())
      .join("\n");
    if (!data) return;
    const payload = JSON.parse(data);
    if (event === "status") onStatus(payload.message || "Working on your evidence…");
    if (event === "result") result = payload;
    if (event === "error") throw new Error(payload.message || "Knowledge query failed.");
  };

  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
    let separator = buffer.indexOf("\n\n");
    while (separator !== -1) {
      consumeEvent(buffer.slice(0, separator));
      buffer = buffer.slice(separator + 2);
      separator = buffer.indexOf("\n\n");
    }
    if (done) break;
  }

  if (!result) throw new Error("Query stream ended before an answer was returned.");
  if (result.retrieval_mode !== "LOCAL_HASH_V1") throw new Error("Provider-free review was not confirmed by the server.");
  return result;
}

export async function checkHealth() {
  try {
    const res = await fetch(`${API_BASE}/health`, {
      method: "GET",
      signal: AbortSignal.timeout(5000),
    });
    if (!res.ok) return false;
    const data = await res.json();
    return data.status === "ok";
  } catch {
    return false;
  }
}

// No auth header or persisted workspace is involved in the fixed synthetic demo.
export async function getPublicDemoCase(caseId, signal) {
  if (!["review","missing","unrelated"].includes(caseId)) throw new Error("Unknown demo case");
  const response = await fetch(`${API_BASE}/api/demo/${caseId}`, { signal, credentials: "omit" });
  if (!response.ok) throw new Error("The sample service is unavailable. Please retry.");
  return response.json();
}

// Explicitly bound to the currently displayed owner; never fall back to an
// earlier account while awaiting a token during a workspace transition.
export async function evidenceRequestFetch(workspaceId, ownerKey, suffix='', body=null, signal) {
  if (!ownerKey || ownerKey!==currentUserId || signal?.aborted) throw new Error('Account changed. Reopen this workspace.');
  const headers=await buildHeaders(body===null ? {} : {'Content-Type':'application/json'});
  if (ownerKey!==currentUserId || signal?.aborted) throw new Error('Account changed. Reopen this workspace.');
  if (currentTokenGetter && !headers.Authorization) throw new Error('Sign in again before accessing evidence requests.');
  const response=await fetch(`${API_BASE}/api/workspaces/${encodeURIComponent(workspaceId)}/evidence-requests${suffix}`,{
    headers,signal,method:body===null?'GET':'POST',...(body===null?{}:{body:JSON.stringify(body)})
  });
  if(ownerKey!==currentUserId || signal?.aborted) throw new Error('Account changed. Reopen this workspace.');
  if(!response.ok){
    let message=response.status===404?'Evidence request or source unavailable.':`Evidence request failed (${response.status}).`;
    try {const data=await response.json();if(typeof data.detail==='string')message=data.detail;} catch{}
    const error=new Error(message);error.status=response.status;throw error;
  }
  const data=await response.json();
  if(ownerKey!==currentUserId || signal?.aborted) throw new Error('Account changed. Reopen this workspace.');
  return data;
}

// Google OAuth codes never enter logs, storage or request URLs. Use the exact
// current owner before and after token acquisition and response parsing.
export async function googleCalendarFetch(workspaceId, ownerKey, suffix='', body=null, signal) {
  if (!ownerKey || ownerKey!==currentUserId || signal?.aborted) throw new Error('Account changed. Reopen this workspace.');
  const headers=await buildHeaders(body===null ? {} : {'Content-Type':'application/json'});
  if (ownerKey!==currentUserId || signal?.aborted) throw new Error('Account changed. Reopen this workspace.');
  if (currentTokenGetter && !headers.Authorization) throw new Error('Sign in again before connecting Calendar.');
  if (!/^\/(authorize|complete|disconnect|preview|confirm|receipts\/[0-9a-f-]{36})$/.test(suffix) && suffix!=='') throw new Error('Invalid Calendar action.');
  const response=await fetch(`${API_BASE}/api/workspaces/${encodeURIComponent(workspaceId)}/google-calendar${suffix}`,{
    headers,signal,method:body===null?'GET':'POST',cache:'no-store',...(body===null?{}:{body:JSON.stringify(body)})
  });
  if(ownerKey!==currentUserId || signal?.aborted) throw new Error('Account changed. Reopen this workspace.');
  if(!response.ok){ const error=new Error(response.status===409?'Calendar authorization or evidence changed. Refresh and try again.':`Calendar action unavailable (${response.status}).`);error.status=response.status;throw error; }
  const data=await response.json();
  if(ownerKey!==currentUserId || signal?.aborted) throw new Error('Account changed. Reopen this workspace.');
  return data;
}

// Decision register uses the same account binding as evidence requests and
// accepts only the bounded review/record operations.
export async function decisionRegisterFetch(workspaceId, ownerKey, suffix='', body=null, signal) {
  if (!ownerKey || ownerKey!==currentUserId || signal?.aborted) throw new Error('Account changed. Reopen this workspace.');
  if (suffix!=='' && !/^\/(?:review\/)?[0-9a-f-]{36}$/.test(suffix)) throw new Error('Unknown decision operation.');
  if (body!==null && suffix!=='') throw new Error('Unknown decision operation.');
  const headers=await buildHeaders(body===null ? {} : {'Content-Type':'application/json'});
  if (ownerKey!==currentUserId || signal?.aborted) throw new Error('Account changed. Reopen this workspace.');
  if (currentTokenGetter && !headers.Authorization) throw new Error('Sign in again before accessing decisions.');
  const response=await fetch(`${API_BASE}/api/workspaces/${encodeURIComponent(workspaceId)}/decisions${suffix}`,{
    headers, signal, cache:'no-store', method:body===null?'GET':'POST', ...(body===null?{}:{body:JSON.stringify(body)})
  });
  if (ownerKey!==currentUserId || signal?.aborted) throw new Error('Account changed. Reopen this workspace.');
  const data=await response.json();
  if (ownerKey!==currentUserId || signal?.aborted) throw new Error('Account changed. Reopen this workspace.');
  if (!response.ok) throw new Error(typeof data.detail==='string'?data.detail:`Decision operation failed (${response.status}).`);
  return data;
}
