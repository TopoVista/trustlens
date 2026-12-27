import {investigate,LIMIT} from './engine.js';
import {makeDecisionDossier} from './decisionDossier.js';
const frozen=value=>{if(value&&typeof value==='object'&&!Object.isFrozen(value)){Object.freeze(value);Object.values(value).forEach(frozen)}return value};
const label=(x)=>{if(typeof x!=='string'||!x.trim()||x.length>100)throw Error('Version labels must be distinct, nonempty and at most 100 characters.');return x.trim()};
export const REVISION_EXAMPLE=Object.freeze({
 documents:[
 {title:'Atlas service requirements',text:'Atlas retention period is 30 days.\nAtlas recovery time objective is 4 hours.'},
 {title:'Atlas operations handbook',text:'Atlas retention period is 30 days.\nAtlas recovery time objective is 4 hours.'},
 {title:'Assurance register',text:'Nimbus audit certification was issued on 2026-10-01.'}
 ],question:'What is Atlas retention period?\nWhat is Atlas recovery time objective?\nWhat is Atlas audit status?',
 sourceId:1,oldLabel:'Service requirements v1',newLabel:'Draft service requirements v2',
 replacement:'Atlas retention period is 90 days.\nAtlas recovery time objective is 4 hours.'
});
export function captureBaseline({documents,question,result,reviews={},synthetic=false}){
 const docs=documents.map(({title,text})=>({title,text}));
 const reproduced=investigate(docs,question);
 if(result&&JSON.stringify(result)!==JSON.stringify(reproduced))throw Error('The dossier no longer matches the supplied sources. Rerun it before capturing a baseline.');
 const review=makeDecisionDossier(reproduced,reviews,synthetic).review;
 return frozen({schema:'trustlens-source-baseline-v1',documents:docs,question,result:reproduced,review,synthetic:Boolean(synthetic)});
}
const digest=async text=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(text)))).map(x=>x.toString(16).padStart(2,'0')).join('');
function cited(result,facet){
 const ids=[...new Set([...facet.citationIds,...facet.bridge.map(e=>e.passage),...facet.differences.flatMap(e=>[e.a,e.b])])];
 const byId=new Map(result.citations.map(c=>[c.id,c]));
 return ids.map(id=>byId.get(id)).filter(Boolean);
}
const spanKey=c=>JSON.stringify([c.document,c.title,c.start,c.end,c.quote]);
const deltas=(a,b)=>{const aset=new Set(a.map(spanKey)),bset=new Set(b.map(spanKey));return {removed:a.filter(x=>!bset.has(spanKey(x))),added:b.filter(x=>!aset.has(spanKey(x)))}};
export async function compareRevision(baseline,sourceId,oldVersion,newVersion,replacement){
 if(baseline?.schema!=='trustlens-source-baseline-v1'||!Number.isInteger(sourceId)||sourceId<1||sourceId>baseline.documents.length)throw Error('Capture a baseline and select a source.');
 oldVersion=label(oldVersion);newVersion=label(newVersion);if(oldVersion===newVersion)throw Error('Use two distinct version labels.');
 if(typeof replacement!=='string'||!replacement.trim()||replacement.length>LIMIT.source)throw Error('Replacement must contain 1–40,000 characters.');
 const oldText=baseline.documents[sourceId-1].text;
 const documents=baseline.documents.map((d,i)=>i===sourceId-1?{title:d.title,text:replacement}:{...d});
 const after=investigate(documents,baseline.question);
 const findings=baseline.result.facets.map(before=>{
  const current=after.facets.find(x=>x.id===before.id);
  if(!current||current.question!==before.question)throw Error('The inquiry changed; capture a new baseline.');
  const old=cited(baseline.result,before),next=cited(after,current),changed=deltas(old,next),sourceRemoved=changed.removed.filter(c=>c.document===sourceId),sourceAdded=changed.added.filter(c=>c.document===sourceId);
  const statusChanged=before.status!==current.status;
  const reasons=[];
  if(sourceAdded.length||sourceRemoved.length)reasons.push('Cited passages in the revised source differ.');
  if(changed.added.some(c=>c.document!==sourceId)||changed.removed.some(c=>c.document!==sourceId))reasons.push('The bounded search selected different evidence from other sources.');
  if(statusChanged)reasons.push('The retrieval outcome changed.');
  const impacted=reasons.length>0;
  return {questionId:before.id,question:before.question,beforeStatus:before.status,afterStatus:current.status,impacted,stillUnresolved:['review','unresolved','competing'].includes(current.status),reasons,before:old,after:next,removed:changed.removed,added:changed.added,priorReview:baseline.review.find(r=>r.questionId===before.id)?.disposition||'pending'};
 });
 const [oldHash,newHash]=await Promise.all([digest(oldText),digest(replacement)]);
 return frozen({schema:'trustlens-source-revision-v1',synthetic:baseline.synthetic,sourceId,title:baseline.documents[sourceId-1].title,oldVersion,newVersion,oldHash,newHash,identicalContent:oldText===replacement,question:baseline.question,findings,reviewResetRequired:oldText!==replacement,afterResult:after,documents});
}
export function revisionPacket(comparison){
 // Exclude full corpus and source text; the exact cited passages remain.
 const {documents,afterResult,...packet}=comparison;
 return {...packet,notice:'Local bounded comparison only. Labels are user-supplied, digest is exact UTF-8 text SHA-256, not signed authority. Prior notes do not transfer to a candidate version. No detected retrieval change does not prove no impact.'};
}
