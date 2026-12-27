import test from 'node:test';
import assert from 'node:assert/strict';
import {investigate,SAMPLE} from './engine.js';
import {BRIEFS,makeInquiry,makeDecisionDossier,decisionSummary,reviewProgress} from './decisionDossier.js';
test('all enterprise templates produce valid bounded inquiries',()=>{
 for(const brief of BRIEFS){const q=makeInquiry(brief.id,'Atlas');const r=investigate(SAMPLE.documents,q);assert.equal(r.facets.length,brief.fields.length);assert.ok(r.facets.length<=6);assert.ok(r.facets.every(f=>f.question.includes('Atlas')));}
 assert.throws(()=>makeInquiry('vendor','X;Y'));assert.throws(()=>makeInquiry('unknown','Atlas'));
});
test('human disposition cannot turn competing or unresolved evidence into a confirmed finding',()=>{
 const r=investigate(SAMPLE.documents,SAMPLE.question);
 const clone=structuredClone(r);
 const dossier=makeDecisionDossier(r,{1:{disposition:'reviewed',note:'The current owner should decide'},3:{disposition:'followup',owner:'Assurance team',action:'Request current report'}},true);
 assert.deepEqual(r,clone);assert.equal(dossier.investigation.facets[0].status,'competing');assert.equal(dossier.investigation.facets[2].status,'review');assert.equal(dossier.review[1].disposition,'pending');
 assert.deepEqual(reviewProgress(r,{1:{disposition:'reviewed'},3:{disposition:'followup'}}),{total:3,reviewed:2,followups:1});
 const txt=decisionSummary(dossier);assert.match(txt,/SYNTHETIC SAMPLE/);assert.match(txt,/Request current report/);assert.match(txt,/Retrieval status: competing/);assert.match(txt,/not evidence, formal approvals/);
 for(const c of r.citations){assert.ok(txt.includes(c.quote));assert.equal(c.quote,SAMPLE.documents[c.document-1].text.slice(c.start,c.end));}
});
test('no review for an unknown facet and no arbitrary disposition or unbounded note',()=>{
 const r=investigate(SAMPLE.documents,SAMPLE.question);
 const d=makeDecisionDossier(r,{1:{disposition:'verified',note:'x'.repeat(900)},999:{owner:'ignored'}});
 assert.equal(d.review.length,3);assert.equal(d.review[0].disposition,'pending');assert.equal(d.review[0].note.length,800);assert.ok(!decisionSummary(d).includes('ignored'));
 assert.throws(()=>makeDecisionDossier(null));
});
