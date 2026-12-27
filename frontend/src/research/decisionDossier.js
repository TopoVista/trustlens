// A human decision worksheet derived from an unchanged evidence investigation.
// No approval, authority, or factual verification is inferred.
export const BRIEFS = [
  {id:'service', label:'Service readiness', description:'Review operational promises before launching a service.', fields:['availability','recovery','retention','audit'], sourceGuide:'Service-level agreement, recovery handbook, retention policy and current assurance register'},
  {id:'vendor', label:'Vendor evaluation', description:'Request evidence of service commitments and constraints.', fields:['availability','recovery','retention','region','audit','budget'], sourceGuide:'Supplier proposal, contractual SLA, security annex, pricing and assurance report'},
  {id:'change', label:'Technical change review', description:'Compare written commitments and scope ahead of a change.', fields:['deadline','budget','recovery','retention'], sourceGuide:'Decision record, approved change request, rollout plan and recovery policy'}
];
const questions={
 availability:'availability',recovery:'recovery time objective',retention:'retention period',
 audit:'audit status',region:'data residency region',budget:'budget',deadline:'delivery deadline'
};
export const REVIEW_OPTIONS=[
 {id:'pending',label:'Not reviewed'},
 {id:'followup',label:'Request more evidence'},
 {id:'blocked',label:'Flag for decision owner'},
 {id:'reviewed',label:'Reviewed by me (not verified)'}
];
const choice=new Map(REVIEW_OPTIONS.map(x=>[x.id,x.label]));
export const EMPTY_REVIEW=Object.freeze({disposition:'pending',owner:'',action:'',note:''});
export function makeInquiry(id,subject){
 const template=BRIEFS.find(b=>b.id===id);
 if(!template)throw Error('Choose an investigation brief.');
 subject=String(subject||'').trim();
 if(!subject||subject.length>80||/[\r\n?;]/.test(subject))throw Error('Enter one service or project name (1–80 characters, without line breaks, ? or ;).');
 return template.fields.map(field=>'What is '+subject+' '+questions[field]+'?').join('\n');
}
export function makeDecisionDossier(result,reviews={},synthetic=false){
 if(!result||result.schema!=='trustlens-research-v1'||!Array.isArray(result.facets))throw Error('Run an investigation first.');
 const items=result.facets.map(f=>{
  const r=reviews[f.id]||EMPTY_REVIEW;
  const disposition=choice.has(r.disposition)?r.disposition:'pending';
  return {questionId:f.id,disposition,owner:String(r.owner||'').slice(0,100).trim(),action:String(r.action||'').slice(0,400).trim(),note:String(r.note||'').slice(0,800).trim()};
 });
 return {schema:'trustlens-decision-dossier-v1',synthetic:Boolean(synthetic),interpretation:'Human notes are not evidence, formal approvals, or verified findings. Unresolved and competing source reports remain unchanged.',investigation:result,review:items};
}
export function reviewProgress(result,reviews){
 const items=makeDecisionDossier(result,reviews).review;
 return {total:items.length,reviewed:items.filter(x=>x.disposition!=='pending').length,followups:items.filter(x=>x.disposition==='followup'||x.disposition==='blocked').length};
}
// Plain text is intentionally not HTML or Markdown: pasted source text is inert.
// Includes the exact retrieved excerpts, not the original full documents.
export function decisionSummary(dossier){
 const {investigation:r,review}=dossier;
 const lines=['TRUSTLENS · HUMAN DECISION DOSSIER',dossier.synthetic?'SYNTHETIC SAMPLE — not an actual case':'LOCAL EXTRACTIVE INVESTIGATION',dossier.interpretation,'','QUESTION AND REVIEW LOG',''];
 const citationIds=new Set();
 for(const f of r.facets){
  const item=review.find(x=>x.questionId===f.id)||EMPTY_REVIEW;
  const ids=[...new Set([...f.citationIds,...f.bridge.map(x=>x.passage),...f.differences.flatMap(x=>[x.a,x.b])])];
  ids.forEach(x=>citationIds.add(x));
  lines.push('Q'+f.id+': '+f.question,'Retrieval status: '+f.status,'Human disposition: '+(choice.get(item.disposition)||'Not reviewed'),'Owner: '+(item.owner||'Unassigned'),'Next action: '+(item.action||'Not recorded'),'Reviewer note: '+(item.note||'None'),'Citations: '+(ids.join(', ')||'None'),'');
 }
 lines.push('SOURCE EXCERPTS — exact excerpts and original character offsets','');
 for(const c of r.citations.filter(x=>citationIds.has(x.id))){
  lines.push('['+c.id+'] '+c.title+' | document '+c.document+' | characters ['+c.start+', '+c.end+')','BEGIN EXCERPT',c.quote,'END EXCERPT','');
 }
 lines.push('Retrieval stop: '+r.stopReason,'','No automatic sharing. Review excerpts and notes for confidential information before distribution.');
 return lines.join('\n');
}
