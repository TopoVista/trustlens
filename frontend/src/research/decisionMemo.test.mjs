import test from 'node:test';
import assert from 'node:assert/strict';
import {investigate,SAMPLE} from './engine.js';
import {assessReadiness,decisionMemoText} from './decisionMemo.js';
test('conflicting report holds irrespective of human disposition, exact citations preserved',()=>{
 const r=investigate(SAMPLE.documents,SAMPLE.question),before=structuredClone(r);
 const m=assessReadiness(r,{1:{disposition:'reviewed'},2:{disposition:'reviewed'},3:{disposition:'reviewed'}},true);
 assert.equal(m.status,'HOLD_CONFLICT');assert.deepEqual(r,before);assert.equal(m.findings[2].status,'NEEDS_EVIDENCE');
 for(const c of m.excerpts)assert.equal(c.quote,SAMPLE.documents[c.document-1].text.slice(c.start,c.end));
 const text=decisionMemoText(m);assert.match(text,/SYNTHETIC SAMPLE/);assert.match(text,/No approval/);assert.match(text,/Atlas retention period is 30 days/);
});
test('missing source cannot be bypassed by user review and empty corpus fails conservative',()=>{
 const r=investigate([{title:'Other',text:'Nimbus retention is 30 days.'}],'What is Atlas retention?');
 assert.equal(assessReadiness(r,{1:{disposition:'reviewed'}}).status,'NEEDS_EVIDENCE');
 assert.equal(assessReadiness(null).status,'NEEDS_EVIDENCE');
 assert.equal(assessReadiness({...r,documents:[]}).status,'NEEDS_EVIDENCE');
});
test('direct report yields only human review; missing citation downgrades',()=>{
 const r=investigate([{title:'SLA',text:'Atlas retention is 30 days.'}],'What is Atlas retention?');
 const m=assessReadiness(r,{1:{disposition:'blocked',owner:'Owner',action:'Check final version'}});
 assert.equal(m.status,'HUMAN_REVIEW');assert.equal(m.openHumanActions,1);assert.match(m.reason,/not approval/);
 assert.equal(assessReadiness({...r,citations:[]}).status,'NEEDS_EVIDENCE');
});
