// Provider-free change/impact derivation for explicitly supplied policy records.
// No fetched references, inferred mappings, automated compliance decisions, or network calls.
const MAX_INPUT = 500_000;
export const MAX_REVIEW_BYTES = 8_000_000;
const byteSize = value => new TextEncoder().encode(value).length;
const MAX_RECORDS = 250;
const MAX_LINKS = 800;
const MAX_TEXT = 5000;
const ID_PATTERN = /^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$/;
const fail = message => { throw new Error(message); };
const plain = x => x !== null && typeof x === 'object' && !Array.isArray(x);
function requiredText(value,label,max=MAX_TEXT) {
  if(typeof value!=='string'||!value.trim()||value.length>max) fail(`${label} must be nonempty text of at most ${max} characters.`);
  return value;
}
function optionalText(value,label,max=MAX_TEXT) { return value===undefined||value===null||value===''?'':requiredText(value,label,max); }
function id(value,label) { if(typeof value!=='string'||!ID_PATTERN.test(value)) fail(`${label} must be a stable identifier (letters, digits, dot, underscore, colon, hyphen).`); return value; }
function arr(value,label,max=MAX_RECORDS) { if(!Array.isArray(value)||value.length>max) fail(`${label} must be a list of at most ${max} entries.`); return value; }
const compareId=(a,b)=>a<b?-1:a>b?1:0;
const byId=(a,b)=>compareId(a.id,b.id);
function unique(items,label) { if(new Set(items.map(x=>x.id)).size!==items.length) fail(`${label} contains duplicate IDs.`); return items; }
function version(value,label) {
  if(!plain(value)) fail(`${label} must be an object.`);
  const records=arr(value.controls,`${label} controls`).map((c,i)=>{
    if(!plain(c)) fail(`${label} record ${i+1} must be an object.`);
    return {id:id(c.id,`${label} control ID`),title:requiredText(c.title,`${label} title`,160),requirement:requiredText(c.requirement,`${label} requirement`),guidance:optionalText(c.guidance,`${label} guidance`)};
  }).sort(byId);
  return {version:requiredText(value.version,`${label} version`,100),source:requiredText(value.source,`${label} source label`,240),controls:unique(records,`${label} controls`)};
}
export function parseImpactInput(raw) {
  if(typeof raw!=='string'||raw.length>MAX_REVIEW_BYTES||byteSize(raw)>MAX_REVIEW_BYTES)fail('Review import must be JSON of at most 8 MB.');
  let parsed;try{parsed=JSON.parse(raw);}catch{fail('Invalid JSON. Check the source packet format.');}
  if(!plain(parsed))fail('Expected a policy impact input object.');
  if(parsed.schema!=='trustlens-impact-review-v1'&&(raw.length>MAX_INPUT||byteSize(raw)>MAX_INPUT))fail('Source input must be JSON of at most 500 KB.');
  const packageValue=parsed.schema==='trustlens-impact-review-v1'?parsed.input:parsed;
  if(!plain(packageValue))fail('The packet is missing its original input.');
  const baseline=version(packageValue.baseline,'Baseline'), current=version(packageValue.current,'Current');
  if(baseline.version===current.version)fail('Baseline and current versions must have distinct version labels.');
  const knownControls=new Set([...baseline.controls,...current.controls].map(c=>c.id));
  const procedures=unique(arr(packageValue.procedures,'Procedures').map((p,i)=>{
    if(!plain(p))fail(`Procedure ${i+1} must be an object.`);
    const dependsOn=arr(p.dependsOn??[],`Dependencies for ${p.id}`,MAX_RECORDS).map(d=>id(d,'Dependency ID')).sort();
    if(new Set(dependsOn).size!==dependsOn.length)fail(`Duplicate dependency on ${p.id}.`);
    return {id:id(p.id,'Procedure ID'),title:requiredText(p.title,'Procedure title',160),owner:optionalText(p.owner,'Owner',160),evidence:optionalText(p.evidence,'Evidence reference',300),dependsOn};
  }).sort(byId),'Procedures');
  const knownProcedures=new Set(procedures.map(p=>p.id));
  let linkCount=0;
  for(const p of procedures){linkCount+=p.dependsOn.length;if(p.dependsOn.some(d=>d===p.id||!knownProcedures.has(d)))fail(`Procedure ${p.id} has an unknown or self dependency.`);}
  const mappings=arr(packageValue.mappings,'Mappings',MAX_LINKS).map((m,i)=>{
    if(!plain(m))fail(`Mapping ${i+1} must be an object.`);
    const controlId=id(m.controlId,'Mapping control ID'), procedureId=id(m.procedureId,'Mapping procedure ID');
    if(!knownControls.has(controlId)||!knownProcedures.has(procedureId))fail(`Mapping ${controlId} → ${procedureId} references an unknown ID.`);
    return {controlId,procedureId,reason:requiredText(m.reason,'Mapping reason',300)};
  }).sort((a,b)=>compareId(a.controlId,b.controlId)||compareId(a.procedureId,b.procedureId));
  if(new Set(mappings.map(m=>`${m.controlId}\0${m.procedureId}`)).size!==mappings.length)fail('Duplicate control-to-procedure mapping.');
  if(linkCount+mappings.length>MAX_LINKS)fail('The total number of mappings and dependencies exceeds 800.');
  const input={baseline,current,procedures,mappings};
  if(byteSize(JSON.stringify(input))>600000)fail('Normalized source exceeds 600 KB. Split the source package.');
  return {input, importedReview: parsed.schema==='trustlens-impact-review-v1'?{digest:parsed.digest,decisions:parsed.decisions}:null};
}
export function prepareNextImpactInput(input,rawVersion) {
  if(typeof rawVersion!=='string'||rawVersion.length>MAX_INPUT||byteSize(rawVersion)>MAX_INPUT)fail('Next version must be JSON of at most 500 KB.');
  let parsed;try{parsed=JSON.parse(rawVersion);}catch{fail('Invalid JSON for next version.');}
  const current=version(parsed,'Next');
  if(current.version===input.current.version)fail('Next version must have a distinct version label.');
  return {baseline:input.current,current,procedures:input.procedures,mappings:input.mappings};
}
export async function fingerprint(value) {
  if(!globalThis.crypto?.subtle)fail('SHA-256 is unavailable in this browser. Use a secure browser context.');
  const bytes=await crypto.subtle.digest('SHA-256', new TextEncoder().encode(JSON.stringify(value)));
  return [...new Uint8Array(bytes)].map(b=>b.toString(16).padStart(2,'0')).join('');
}
function paths(controlId, input) {
  const procedures=new Map(input.procedures.map(p=>[p.id,p]));
  const reverse=new Map();
  for(const p of input.procedures)for(const d of p.dependsOn){if(!reverse.has(d))reverse.set(d,[]);reverse.get(d).push(p.id);}
  const direct=input.mappings.filter(m=>m.controlId===controlId);
  const hits=new Map(); const queue=[];
  for(const m of direct){hits.set(m.procedureId,{procedure:procedures.get(m.procedureId),distance:0,path:[m.procedureId],reason:m.reason});queue.push(m.procedureId);}
  for(let idx=0;idx<queue.length;idx++){
    const current=queue[idx], from=hits.get(current);
    for(const next of reverse.get(current)||[]){if(hits.has(next))continue;hits.set(next,{procedure:procedures.get(next),distance:from.distance+1,path:[...from.path,next],reason:'Explicit procedure dependency'});queue.push(next);}
  }
  return [...hits.values()].sort((a,b)=>a.distance-b.distance||byId(a.procedure,b.procedure));
}
export function deriveChanges(input) {
  const old=new Map(input.baseline.controls.map(c=>[c.id,c])), next=new Map(input.current.controls.map(c=>[c.id,c]));
  const changes=[...new Set([...old.keys(),...next.keys()])].sort().map(controlId=>{
    const before=old.get(controlId)||null,after=next.get(controlId)||null;
    const changedFields=before&&after?['title','requirement','guidance'].filter(k=>before[k]!==after[k]):[];
    const category=!before?'added':!after?'removed':changedFields.includes('requirement')?'requirement changed':changedFields.length?'context changed':'unchanged';
    const impact=category==='unchanged'?[]:paths(controlId,input);
    return {controlId,before,after,category,changedFields,impact,unmapped:category!=='unchanged'&&!impact.length};
  });
  return changes;
}
const STATES=new Set(['review required','assign follow-up','no impact after review','defer']);
export function validateDecision(change, draft) {
  if(!change||change.category==='unchanged')fail('Only changed records can be reviewed.');
  if(!plain(draft)||!STATES.has(draft.status))fail('Choose a review status.');
  const reason=requiredText(draft.reason,'Review rationale',1000), owner=optionalText(draft.owner,'Review owner',160);
  if(draft.status==='assign follow-up'&&!owner)fail('Confirm an owner before assigning a follow-up.');
  return {status:draft.status,reason,owner};
}
export async function assembleImpact(raw) {
  const {input,importedReview}=parseImpactInput(raw);
  const digest=await fingerprint(input), baselineDigest=await fingerprint(input.baseline), currentDigest=await fingerprint(input.current);
  const changes=deriveChanges(input); let decisions={};
  if(importedReview){
    if(importedReview.digest!==digest)fail('The saved review does not match its source version and mappings. Import original data without decisions to prepare a new review.');
    if(!plain(importedReview.decisions))fail('Saved decisions must be an object.');
    for(const [key,value] of Object.entries(importedReview.decisions)){const normalized=validateDecision(changes.find(c=>c.controlId===key),value);decisions={...decisions,[key]:normalized};}
  }
  return {input,digest,baselineDigest,currentDigest,changes,decisions};
}
export function exportImpactPacket(model,decisions) {
  const normalized={};
  for(const [key,value] of Object.entries(decisions||{})){if(!model.changes.find(c=>c.controlId===key))fail('Decision does not belong to this change set.');Object.defineProperty(normalized,key,{value:validateDecision(model.changes.find(c=>c.controlId===key),value),enumerable:true});}
  const packet={schema:'trustlens-impact-review-v1',scope:'Locally prepared decision-support record, not a compliance assessment or verification. Impact findings are recomputed on import.',digest:model.digest,baselineDigest:model.baselineDigest,currentDigest:model.currentDigest,input:model.input,decisions:normalized};
  if(byteSize(JSON.stringify(packet))>MAX_REVIEW_BYTES)fail('The review is larger than the 8 MB reopen limit. Shorten reviewer notes before exporting.');
  return packet;
}
export const SYNTHETIC_PACKET={baseline:{version:'1.0',source:'Synthetic vendor operations handbook v1',controls:[{id:'OPS-01',title:'Receipt review',requirement:'Review delivery receipts monthly.',guidance:'Keep a review log.'},{id:'OPS-02',title:'Supplier registration',requirement:'Keep an approved supplier list.',guidance:'Record the registration reference.'},{id:'OPS-03',title:'Exception reporting',requirement:'Escalate open exceptions within 10 calendar days.',guidance:''}]},current:{version:'2.0',source:'Synthetic vendor operations handbook v2',controls:[{id:'OPS-01',title:'Receipt review',requirement:'Review delivery receipts weekly.',guidance:'Keep a review log.'},{id:'OPS-02',title:'Supplier registration',requirement:'Keep an approved supplier list.',guidance:'Include the approver name in the registration reference.'},{id:'OPS-04',title:'Delivery confirmation',requirement:'Record a named contact for disputed deliveries.',guidance:''}]},procedures:[{id:'PROC-A',title:'Receipt check schedule',owner:'Receiving team',evidence:'Receipt review log',dependsOn:[]},{id:'PROC-B',title:'Monthly operating report',owner:'Operations lead',evidence:'Monthly dashboard export',dependsOn:['PROC-A']},{id:'PROC-C',title:'Supplier register maintenance',owner:'Procurement',evidence:'Supplier register',dependsOn:[]},{id:'PROC-D',title:'Exception review',owner:'Operations lead',evidence:'Exception register',dependsOn:[]}],mappings:[{controlId:'OPS-01',procedureId:'PROC-A',reason:'Review schedule is governed by OPS-01.'},{controlId:'OPS-02',procedureId:'PROC-C',reason:'Supplier register guidance is linked explicitly.'},{controlId:'OPS-03',procedureId:'PROC-D',reason:'Exception escalation uses the prior control.'}]};
