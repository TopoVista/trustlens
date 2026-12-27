// Conservative evidence-readiness policy, not a legal/business approval engine.
import {makeDecisionDossier} from './decisionDossier.js';
export const DECISION_LABELS={
 HOLD_CONFLICT:'Hold — conflicting evidence',
 NEEDS_EVIDENCE:'Needs evidence',
 HUMAN_REVIEW:'Ready for human review'
};
export function assessReadiness(result,reviews={},synthetic=false){
 const valid=result?.schema==='trustlens-research-v1'&&Array.isArray(result.facets)&&Array.isArray(result.citations);
 if(!valid||!result.facets.length||!Array.isArray(result.documents)||!result.documents.length){
  return {schema:'trustlens-decision-memo-v1',status:'NEEDS_EVIDENCE',synthetic:Boolean(synthetic),question:'',reason:'No complete investigation with sources is available.',findings:[],openHumanActions:0,excerpts:[]};
 }
 const dossier=makeDecisionDossier(result,reviews,synthetic);
 const sourceMap=new Map(result.citations.map(c=>[c.id,c]));
 const findings=result.facets.map(f=>{
  const cited=[...new Set([...f.citationIds,...f.bridge.map(e=>e.passage),...f.differences.flatMap(e=>[e.a,e.b])])].filter(id=>sourceMap.has(id));
  // A conflict remains a hold even if the user marked it done. A reported
  // result needs direct cited evidence; bridge evidence alone is not enough.
  const direct=f.citationIds.some(id=>sourceMap.has(id));
  const status=f.status==='competing'?'HOLD_CONFLICT':f.status==='reported'&&direct?'HUMAN_REVIEW':'NEEDS_EVIDENCE';
  const r=dossier.review.find(x=>x.questionId===f.id);
  return {questionId:f.id,question:f.question,sourceStatus:f.status,status,citationIds:cited,humanDisposition:r.disposition,humanOwner:r.owner,humanAction:r.action,reason:status==='HOLD_CONFLICT'?'Different reports remain in the evidence record; a decision owner must establish authority, applicability and version.':status==='NEEDS_EVIDENCE'?'No directly supported report was established by this retrieval; request source evidence before deciding.':'A directly cited report was retrieved; a human still needs to check scope, freshness and authority.'};
 });
 const status=findings.some(f=>f.status==='HOLD_CONFLICT')?'HOLD_CONFLICT':findings.some(f=>f.status==='NEEDS_EVIDENCE')?'NEEDS_EVIDENCE':'HUMAN_REVIEW';
 const reason=status==='HOLD_CONFLICT'?'At least one question has competing reports. Resolve those differences before relying on the evidence for a decision.':status==='NEEDS_EVIDENCE'?'At least one question lacks a directly cited report. Collect and review the missing evidence.':'Each question has a direct cited report and no detected competing report. This is a readiness suggestion for human review, not approval or factual verification.';
 const ids=new Set(findings.flatMap(f=>f.citationIds));
 const openHumanActions=findings.filter(f=>f.humanAction||['followup','blocked'].includes(f.humanDisposition)).length;
 return {schema:'trustlens-decision-memo-v1',status,synthetic:Boolean(synthetic),question:result.question,reason,findings,openHumanActions,excerpts:result.citations.filter(c=>ids.has(c.id))};
}
export function decisionMemoText(m){
 const lines=['TRUSTLENS — EVIDENCE READINESS MEMO',m.synthetic?'SYNTHETIC SAMPLE':'LOCAL EXTRACTIVE INVESTIGATION','Recommendation: '+DECISION_LABELS[m.status],m.reason,'Human follow-up entries: '+m.openHumanActions,'No approval, guarantee, or factual verification is implied.',''];
 for(const f of m.findings){
  lines.push('Q'+f.questionId+': '+f.question,'Recommendation: '+DECISION_LABELS[f.status],f.reason,'Source status: '+f.sourceStatus,'References: '+(f.citationIds.join(', ')||'None'),'Human disposition: '+f.humanDisposition,'Owner: '+(f.humanOwner||'Unassigned'),'Recorded action: '+(f.humanAction||'None'),'');
 }
 lines.push('EXACT RETRIEVED EXCERPTS');
 for(const c of m.excerpts)lines.push('['+c.id+'] '+c.title+' | document '+c.document+' | characters ['+c.start+', '+c.end+')','BEGIN EXCERPT',c.quote,'END EXCERPT','');
 return lines.join('\n')+'\nReview confidentiality before sharing. No external action was taken.\n';
}
