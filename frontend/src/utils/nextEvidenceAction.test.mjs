import test from 'node:test';import assert from 'node:assert/strict';import {nextEvidenceAction} from './nextEvidenceAction.js';
test('abstention remains actionable without inferring a factual verdict',()=>{
 const e=[{passage:'synthetic excerpt'}];
 assert.match(nextEvidenceAction({response_status:'INSUFFICIENT_EVIDENCE'}),/No factual conclusion/);
 assert.match(nextEvidenceAction({evidence:e,contradictions:[{severity:'HIGH'}]}),/same entity, unit, time and lifecycle stage/);
 assert.match(nextEvidenceAction({evidence:e,contradictions:[{severity:'NOTICE'}]}),/not proof of a contradiction/);
 assert.match(nextEvidenceAction({evidence:e,response_status:'PARTIAL',unknowns:['stage']}),/missing qualifier/);
 assert.equal(nextEvidenceAction({evidence:e,response_status:'EVIDENCE_REPORTED'}),null);
 assert.equal(nextEvidenceAction(null),null);
});
