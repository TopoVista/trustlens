/** Deterministic next-step guidance only; never resolves or invents factual claims. */
export function nextEvidenceAction(result){
 if(!result||typeof result!=='object')return null;
 const evidence=Array.isArray(result.evidence)?result.evidence:[];
 const conflicts=Array.isArray(result.contradictions)?result.contradictions:[];
 const unknowns=Array.isArray(result.unknowns)?result.unknowns:[];
 if(result.response_status==='INSUFFICIENT_EVIDENCE'||!evidence.length)
   return 'Add a source that directly addresses the requested entity, field and date or stage; then ask again. No factual conclusion is established.';
 if(conflicts.some(x=>x?.severity==='HIGH'||x?.comparability==='POTENTIALLY_COMPARABLE'))
   return 'Compare the linked passages, confirm that they describe the same entity, unit, time and lifecycle stage, and find the controlling source or explicit revision before choosing a value.';
 if(conflicts.length)
   return 'Check the source lifecycle and version context. Different stages or revisions are not proof of a contradiction; do not choose a prevailing value automatically.';
 if(result.response_status==='PARTIAL'||unknowns.length)
   return 'Use the unresolved items below to locate the missing qualifier or source passage. Rerun the same question after adding that evidence.';
 return null;
}
