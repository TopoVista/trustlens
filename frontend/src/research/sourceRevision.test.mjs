import test from 'node:test';
import assert from 'node:assert/strict';
import {investigate} from './engine.js';
import {captureBaseline,compareRevision,revisionPacket,REVISION_EXAMPLE} from './sourceRevision.js';
const example=()=>captureBaseline({...REVISION_EXAMPLE,reviews:{1:{disposition:'reviewed',owner:'Security'}},synthetic:true});
test('realistic policy update yields changed retention with competing reports, unaffected recovery, and missing audit evidence',async()=>{
 const b=example(),c=await compareRevision(b,1,'v1','v2',REVISION_EXAMPLE.replacement);
 assert.deepEqual(c.findings.map(f=>[f.impacted,f.beforeStatus,f.afterStatus]),[[true,'reported','competing'],[false,'reported','reported'],[false,'unresolved','unresolved']]);
 assert.equal(c.findings[0].priorReview,'reviewed');assert.equal(c.reviewResetRequired,true);
 assert.notEqual(c.oldHash,c.newHash);assert.match(c.oldHash,/^[0-9a-f]{64}$/);
 for(const f of c.findings){for(const span of f.before)assert.equal(span.quote,b.documents[span.document-1].text.slice(span.start,span.end));for(const span of f.after)assert.equal(span.quote,c.documents[span.document-1].text.slice(span.start,span.end));}
 assert.equal(b.documents[0].text,REVISION_EXAMPLE.documents[0].text);assert.throws(()=>{b.documents[0].text='changed'});assert.equal(revisionPacket(c).documents,undefined);
});
test('identical source and unrelated source edit do not claim impact; prior notes not transferred to candidate',async()=>{
 const b=example(),same=await compareRevision(b,1,'v1','v2',b.documents[0].text);
 assert.ok(same.identicalContent);assert.equal(same.oldHash,same.newHash);assert.ok(same.findings.every(x=>!x.impacted));assert.equal(same.reviewResetRequired,false);
 const unrelated=await compareRevision(b,3,'v1','v2','Nimbus audit certification was issued on 2027-10-01.');
 assert.ok(unrelated.findings.every(x=>!x.impacted));assert.equal(unrelated.reviewResetRequired,true);
});
test('replacement removes direct report and stale mismatched baseline is rejected',async()=>{
 const docs=[{title:'Policy',text:'Atlas retention period is 30 days.'}];
 const question='What is Atlas retention?',result=investigate(docs,question);
 const b=captureBaseline({documents:docs,question,result});
 const c=await compareRevision(b,1,'v1','v2','Nimbus retention period is 90 days.');
 assert.equal(c.findings[0].afterStatus,'unresolved');assert.equal(c.findings[0].impacted,true);assert.equal(c.findings[0].removed.length,1);
 assert.throws(()=>captureBaseline({documents:[{title:'Policy',text:'Atlas retention period is 60 days.'}],question,result}),/no longer matches/);
 await assert.rejects(compareRevision(b,0,'v1','v2','x'));await assert.rejects(compareRevision(b,1,'v1','v1','x'));await assert.rejects(compareRevision(b,1,'v1','v2',''));
});
