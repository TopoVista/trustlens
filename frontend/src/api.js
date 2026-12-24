// Vite replaces VITE_API_URL while building the bundle. Never hard-code a
// production backend here: Vercel preview and production builds must point at
// the endpoint configured for that deployment.
const API_BASE = (import.meta.env.VITE_API_URL || "http://localhost:8000")
  .trim()
  .replace(/\/+$/, "");

let currentUserId = null;
let currentTokenGetter = null;
let authContextVersion = 0;

/**
 * Configure active authenticated user context for API requests.
 */
export function setAuthContext(userId, tokenGetter = null) {
  currentUserId = userId;
  currentTokenGetter = tokenGetter;
  authContextVersion += 1;
}

// Capture the authenticated context before awaiting token retrieval. A later
// account change must not replace the identity or dispatch the old payload.
async function scopedFetch(url, options = {}, isCurrent = () => true) {
  const version = authContextVersion;
  const owner = currentUserId;
  const tokenGetter = currentTokenGetter;
  const ensureCurrent = () => {
    if (!owner || version !== authContextVersion || !isCurrent()) {
      throw new Error("Request cancelled before dispatch because the active account or workspace changed");
    }
  };
  ensureCurrent();
  const headers = { ...options.headers, "x-user-id": owner };
  if (typeof tokenGetter === "function") {
    const token = await tokenGetter();
    ensureCurrent();
    if (typeof token !== "string" || !token.trim()) throw new Error("Authentication is not ready");
    headers.Authorization = `Bearer ${token}`;
  }
  ensureCurrent();
  return fetch(url, { ...options, headers });
}

// --- Knowledge Intelligence Workspace APIs (Per-User Hard Disk Isolation) ---

export async function getUserStorageInfo() {
  const res = await scopedFetch(`${API_BASE}/api/me/storage`);
  if (!res.ok) throw new Error("Failed to fetch user storage metrics");
  return res.json();
}

export async function listWorkspaces() {
  const res = await scopedFetch(`${API_BASE}/api/workspaces`);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try { detail = (await res.json()).detail || detail; } catch {}
    throw new Error(`Failed to fetch workspaces: ${detail}`);
  }
  return res.json();
}

export async function createWorkspace(name, description = "", isCurrent = () => true) {
  const res = await scopedFetch(`${API_BASE}/api/workspaces`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name, description }),
  }, isCurrent);
  if (!res.ok) throw new Error("Failed to create workspace");
  return res.json();
}

export async function getWorkspaceHealth(workspaceId) {
  const res = await scopedFetch(`${API_BASE}/api/workspaces/${workspaceId}/health`);
  if (!res.ok) throw new Error("Failed to fetch workspace health");
  return res.json();
}

export async function getWorkspaceDiscoveries(workspaceId) {
  const res = await scopedFetch(`${API_BASE}/api/workspaces/${workspaceId}/discoveries`);
  if (!res.ok) throw new Error("Failed to fetch discoveries");
  return res.json();
}

export async function uploadDocument(workspaceId, { title, filename, raw_content, file_type = "text", authority_level = "HIGH" }, isCurrent = () => true) {
  const res = await scopedFetch(`${API_BASE}/api/workspaces/${workspaceId}/documents`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      title,
      filename: filename || `${title.toLowerCase().replace(/\s+/g, "_")}.txt`,
      raw_content,
      file_type,
      authority_level,
    }),
  }, isCurrent);
  if (!res.ok) {
    let msg = "Failed to ingest document";
    try { const j = await res.json(); msg = j.detail || msg; } catch {}
    throw new Error(msg);
  }
  return res.json();
}

export async function getWorkspaceDocuments(workspaceId) {
  const res = await scopedFetch(`${API_BASE}/api/workspaces/${workspaceId}/documents`);
  if (!res.ok) throw new Error("Failed to fetch documents");
  return res.json();
}

export async function getWorkspaceClaims(workspaceId) {
  const res = await scopedFetch(`${API_BASE}/api/workspaces/${workspaceId}/claims`);
  if (!res.ok) throw new Error("Failed to fetch claims");
  return res.json();
}

export async function getWorkspaceEntities(workspaceId) {
  const res = await scopedFetch(`${API_BASE}/api/workspaces/${workspaceId}/entities`);
  if (!res.ok) throw new Error("Failed to fetch entities");
  return res.json();
}

export async function getWorkspaceGraph(workspaceId, options = {}) {
  const params = new URLSearchParams();
  if (options.mode) params.set('mode', options.mode);
  if (options.minConfidence !== undefined) params.set('min_confidence', String(options.minConfidence));
  if (options.documentId) params.set('document_id', options.documentId);
  if (options.limit) params.set('limit', String(options.limit));
  const suffix = params.toString() ? `?${params}` : '';
  const res = await scopedFetch(`${API_BASE}/api/workspaces/${workspaceId}/graph${suffix}`);
  if (!res.ok) throw new Error('Failed to fetch workspace graph');
  return res.json();
}

export async function getWorkspaceGraphNode(workspaceId, nodeId) {
  const res = await scopedFetch(`${API_BASE}/api/workspaces/${workspaceId}/graph/nodes/${encodeURIComponent(nodeId)}`);
  if (!res.ok) throw new Error('Failed to fetch graph node details');
  return res.json();
}

export async function getWorkspaceGraphPath(workspaceId, source, target) {
  const params = new URLSearchParams({ source, target });
  const res = await scopedFetch(`${API_BASE}/api/workspaces/${workspaceId}/graph/path?${params}`);
  if (!res.ok) throw new Error('Failed to find a reasoning path');
  return res.json();
}

export async function getWorkspaceTimeline(workspaceId) {
  const res = await scopedFetch(`${API_BASE}/api/workspaces/${workspaceId}/timeline`);
  if (!res.ok) throw new Error("Failed to fetch timeline");
  return res.json();
}

export async function getWorkspaceRules(workspaceId) {
  const res = await scopedFetch(`${API_BASE}/api/workspaces/${workspaceId}/rules`);
  if (!res.ok) throw new Error("Failed to fetch rules");
  return res.json();
}

export async function addWorkspaceRule(workspaceId, { rule_type, rule_key, rule_value }, isCurrent = () => true) {
  const res = await scopedFetch(`${API_BASE}/api/workspaces/${workspaceId}/rules`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ rule_type, rule_key, rule_value }),
  }, isCurrent);
  if (!res.ok) throw new Error("Failed to add semantic rule");
  return res.json();
}

// The private UI only renders the actual extractive local-review wire contract.
// A matching unsigned receipt binds the report fields, not authorship or truth.
const wireObject=value=>value!==null&&typeof value==="object"&&!Array.isArray(value);
const wireString=value=>typeof value==="string";
const wireNumber=value=>typeof value==="number"&&Number.isFinite(value);
const wireList=(value,predicate)=>Array.isArray(value)&&value.every(predicate);
const optionalStrings=(o,keys)=>keys.every(k=>o[k]==null||wireString(o[k]));
const optionalCitations=o=>o.citation_ids==null||wireList(o.citation_ids,n=>Number.isInteger(n)&&n>0);
const wireClaim=o=>wireObject(o)&&optionalStrings(o,["id","claim_text","statement","claim","status","scope","source_document","authority","cited_passage","supporting_evidence"])&&optionalCitations(o)
  &&(o.confidence==null||wireNumber(o.confidence))&&(o.evidence==null||wireList(o.evidence,e=>wireObject(e)&&optionalStrings(e,["exact_passage"])));
const wireEvidence=o=>wireObject(o)&&["source","filename","passage","location"].every(k=>wireString(o[k]))&&wireNumber(o.score)
  &&optionalStrings(o,["id","document_id","chunk_id","authority_level","chunk_sha256","document_title","title","snippet","text","authority"])
  &&["citation_id","span_start","span_end"].every(k=>o[k]==null||Number.isInteger(o[k]));
const wireConflict=o=>wireObject(o)&&optionalCitations(o)&&optionalStrings(o,["id","cause","title","statement","field","severity","doc_a","doc_b","claim_a","claim_b","explanation","detail","conflict_description","summary","comparability"]);
// JSON semantic equality for a result and its receipt. Array order is part
// of the report, object key order is not. Do not strip fields or coerce values.
// Iterative traversal avoids recursion on maliciously nested JSON.
function sameReportJson(left,right){
  const pending=[[left,right]];
  let visited=0;
  while(pending.length){
    const [a,b]=pending.pop();
    if(++visited>250000)return false;
    if(a===b)continue;
    if(Array.isArray(a)||Array.isArray(b)){
      if(!Array.isArray(a)||!Array.isArray(b)||a.length!==b.length)return false;
      for(let i=0;i<a.length;i++)pending.push([a[i],b[i]]);
      continue;
    }
    if(!wireObject(a)||!wireObject(b))return false;
    const keys=Object.keys(a);
    if(keys.length!==Object.keys(b).length)return false;
    for(const key of keys){
      if(!Object.prototype.hasOwnProperty.call(b,key))return false;
      pending.push([a[key],b[key]]);
    }
  }
  return true;
}
const rejectWire=()=>{throw new Error("Provider-free review was not confirmed: invalid or mismatched evidence response. No answer was accepted.");};
const matchesScope=(o,owner,workspace)=>["owner_id","user_id"].every(k=>!(k in o)||o[k]===owner)&&(!("workspace_id" in o)||o.workspace_id===workspace);
function validateLocalReview(result,query,owner,workspace){
  if(!wireObject(result)||result.query!==query||!matchesScope(result,owner,workspace)||result.retrieval_mode!=="LOCAL_HASH_V1"||result.verification_mode!=="EXTRACTIVE_REPORT"
    ||!["EVIDENCE_REPORTED","PARTIAL","INSUFFICIENT_EVIDENCE"].includes(result.response_status)||!wireString(result.intent)||!wireString(result.answer)
    ||!wireNumber(result.confidence)||result.confidence<0||result.confidence>1||!wireNumber(result.answer_coverage)||result.answer_coverage<0||result.answer_coverage>1
    ||!wireNumber(result.latency_ms)||result.latency_ms<0||!wireObject(result.related_knowledge)
    ||!wireList(result.claims,wireClaim)||!wireList(result.evidence,wireEvidence)||!wireList(result.contradictions,wireConflict)
    ||!wireList(result.assumptions,wireString)||!wireList(result.unknowns,wireString)||!wireList(result.plan_trace,wireString))rejectWire();
  const receipt=result.review_receipt;
  if(!wireObject(receipt)||!wireString(receipt.payload_json)||receipt.payload_json.length>2*1024*1024||!wireString(receipt.sha256)||!(/^[a-f0-9]{64}$/).test(receipt.sha256)||receipt.signature!==null)rejectWire();
  let payload;
  try{payload=JSON.parse(receipt.payload_json);}catch{rejectWire();}
  if(!wireObject(payload)||payload.format!=="trustlens/evidence-review/2"||payload.scope!=="PRIVATE_WORKSPACE"||payload.retrieval_mode!=="LOCAL_HASH_V1"
    ||payload.retrieval_scope!=="RETRIEVED_CANDIDATES_ONLY"||payload.review_state!=="UNREVIEWED"||payload.query!==query||!matchesScope(payload,owner,workspace)
    ||payload.answer!==result.answer||payload.verification_mode!==result.verification_mode||payload.response_status!==result.response_status||payload.coverage!==result.answer_coverage
    ||!wireList(payload.source_candidates,wireObject)||!wireList(payload.claims,wireClaim)||!wireList(payload.evidence,wireEvidence)||!wireList(payload.discrepancies,wireConflict)
    ||!wireList(payload.unknowns,wireString)||!wireList(payload.assumptions,wireString)
    ||!sameReportJson(payload.claims,result.claims)||!sameReportJson(payload.evidence,result.evidence)||!sameReportJson(payload.discrepancies,result.contradictions)
    ||!sameReportJson(payload.unknowns,result.unknowns)||!sameReportJson(payload.assumptions,result.assumptions))rejectWire();
  return result;
}
function queryScope(workspace,query,isCurrent){
  const owner=currentUserId,version=authContextVersion;
  const current=()=>owner===currentUserId&&version===authContextVersion&&isCurrent();
  const accept=result=>{if(!current())throw new Error("Review cancelled because the active account or workspace changed.");return validateLocalReview(result,query,owner,workspace);};
  return {current,accept};
}

export async function queryKnowledge(workspaceId, query, isCurrent = () => true) {
  const scope=queryScope(workspaceId,query,isCurrent);
  const res = await scopedFetch(`${API_BASE}/api/workspaces/${workspaceId}/query-local`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query }),
  }, scope.current);
  if (!res.ok) {
    let msg = "Query execution failed";
    try { const j = await res.json(); msg = j.detail || msg; } catch {}
    throw new Error(msg);
  }
  let result;try{result=await res.json();}catch{rejectWire();}
  return scope.accept(result);
}

/**
 * Run a workspace query over a POST-based SSE stream. Status messages are
 * transient pipeline updates; the final `result` event is the normal answer
 * contract consumed by the rest of the UI.
 */
export async function queryKnowledgeStream(workspaceId, query, onStatus = () => {}, isCurrent = () => true) {
  const scope=queryScope(workspaceId,query,isCurrent);
  const res = await scopedFetch(`${API_BASE}/api/workspaces/${workspaceId}/query-local/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "Accept": "text/event-stream" },
    body: JSON.stringify({ query }),
  }, scope.current);
  if (res.status === 404) throw new Error("Provider-free review is unavailable on this server version. Try again after the update.");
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
    if(!block.trim()||block.split("\n").every(line=>!line.trim()||line.startsWith(":")))return;
    if(result!==null)rejectWire(); // No event after the terminal result.
    const lines=block.split("\n");
    const eventLines=lines.filter(line=>line.startsWith("event:"));
    const data=lines.filter(line=>line.startsWith("data:")).map(line=>line.slice(5).trim()).join("\n");
    if(eventLines.length!==1||!data)rejectWire();
    const event=eventLines[0].slice(6).trim();
    let payload;try{payload=JSON.parse(data);}catch{rejectWire();}
    if(event==="status"&&wireObject(payload)&&wireString(payload.message)&&scope.current())onStatus(payload.message);
    else if(event==="status"&&wireObject(payload)&&wireString(payload.message))throw new Error("Review cancelled because the active account or workspace changed.");
    else if(event==="result"){result=scope.accept(payload);}
    else if(event==="error")throw new Error("Knowledge query failed.");
    else rejectWire();
  };
  try{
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
    if(buffer.trim()||result===null)rejectWire();
    return scope.accept(result);
  }catch(error){try{await reader.cancel();}catch{}throw error;}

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
