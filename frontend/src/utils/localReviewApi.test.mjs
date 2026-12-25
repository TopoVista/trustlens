import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash, webcrypto } from 'node:crypto';
import {verifyReceiptBytes} from './receiptIntegrity.js';
import { readFileSync } from 'node:fs';
const source=readFileSync(new URL('../api.js',import.meta.url),'utf8').replace('import.meta.env.VITE_API_URL','"http://fixture.invalid"');
const mod=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
mod.setAuthContext('synthetic-test',async()=> 'synthetic-token');
test('new client never falls back to provider-capable legacy endpoint',async()=>{
 const seen=[]; globalThis.fetch=async(url)=>{seen.push(url);return new Response('',{status:404});};
 await assert.rejects(mod.queryKnowledgeStream('fixture','query'),/Provider-free review is unavailable/);
 assert.deepEqual(seen,['http://fixture.invalid/api/workspaces/fixture/query-local/stream']);
});
const fixture=(query='query')=>{
 const r={query,intent:'DIRECT_QUERY',answer:'No report.',confidence:0,claims:[],evidence:[],contradictions:[],assumptions:['Declared sources'],unknowns:['Missing'],related_knowledge:{},plan_trace:['Local'],latency_ms:1,response_status:'INSUFFICIENT_EVIDENCE',answer_coverage:0,verification_mode:'EXTRACTIVE_REPORT',retrieval_mode:'LOCAL_HASH_V1'};
 r.review_receipt={payload_json:JSON.stringify({format:'trustlens/evidence-review/2',scope:'PRIVATE_WORKSPACE',query,answer:r.answer,retrieval_scope:'RETRIEVED_CANDIDATES_ONLY',source_candidates:[],review_state:'UNREVIEWED',claims:[],evidence:[],discrepancies:[],unknowns:r.unknowns,assumptions:r.assumptions,response_status:r.response_status,verification_mode:r.verification_mode,coverage:r.answer_coverage,retrieval_mode:r.retrieval_mode}),sha256:'a'.repeat(64),signature:null};return r;
};
const frame=x=>'event: result\ndata: '+JSON.stringify(x)+'\n\n';
const receiptMutate=(r,change)=>{r.review_receipt.payload_json=JSON.stringify({...JSON.parse(r.review_receipt.payload_json),...change});return r};
test('valid full local-mode result on each route; missing mode refused',async()=>{
 const valid=fixture();
 globalThis.fetch=async()=>new Response(frame({}));
 await assert.rejects(mod.queryKnowledgeStream('fixture','query'),/not confirmed/);
 globalThis.fetch=async()=>new Response(frame(valid));
 assert.deepEqual(await mod.queryKnowledgeStream('fixture','query'),valid);
 globalThis.fetch=async()=>new Response(JSON.stringify(valid));
 assert.deepEqual(await mod.queryKnowledge('fixture','query'),valid);
});
test('wrong echo, shape, private receipt scope and identity refused on BOTH local routes',async()=>{
 const cases=[
   {...fixture(),query:'wrong synthetic query',review_receipt:{payload_json:'{"scope":"PUBLIC_SYNTHETIC","retrieval_mode":"REMOTE"}'}},
   {...fixture(),claims:null,evidence:null},
   {...fixture(),query:'wrong'}, {...fixture(),workspace_id:'wrong'}, {...fixture(),owner_id:'wrong'}, {...fixture(),user_id:'wrong'},
   receiptMutate(fixture(),{scope:'PUBLIC_SYNTHETIC'}),receiptMutate(fixture(),{retrieval_mode:'REMOTE'}),receiptMutate(fixture(),{query:'wrong'}),receiptMutate(fixture(),{workspace_id:'wrong'}),receiptMutate(fixture(),{owner_id:'wrong'}),
   receiptMutate(fixture(),{answer:'wrong'}),{...fixture(),retrieval_mode:'REMOTE'},{...fixture(),claims:[null]},{...fixture(),evidence:[{source:{}}]},
   {...fixture(),contradictions:[{field:{}}]},{...fixture(),unknowns:[{}]},{...fixture(),plan_trace:[null]}, {...fixture(),review_receipt:null},
   {...fixture(),claims:[{status:4}]}, {...fixture(),claims:[{citation_ids:'wrong'}]}, {...fixture(),answer_coverage:2}, {...fixture(),confidence:null}
 ];
 for(const invalid of cases){
   globalThis.fetch=async()=>new Response(frame(invalid)); await assert.rejects(mod.queryKnowledgeStream('fixture','query'),/not confirmed/);
   globalThis.fetch=async()=>new Response(JSON.stringify(invalid)); await assert.rejects(mod.queryKnowledge('fixture','query'),/not confirmed/);
 }
});
test('one complete terminal result only; malformed SSE never renders',async()=>{
 const valid=fixture();
 for(const invalid of [frame(valid)+frame({...valid,answer:'second'}),frame(valid)+'event: status\ndata: {"message":"late"}\n\n',frame(valid)+'event: error\ndata: {}\n\n',frame(valid).slice(0,-2),frame(valid)+'junk', 'event: result\ndata: {broken}\n\n']){
   globalThis.fetch=async()=>new Response(invalid);
   await assert.rejects(mod.queryKnowledgeStream('fixture','query'),/not confirmed/);
 }
});
test('owner change during awaited response refuses valid old result',async()=>{
 let resolve;globalThis.fetch=()=>new Promise(r=>resolve=r);mod.setAuthContext('synthetic-test',async()=>'fixture-token');
 const p=mod.queryKnowledge('fixture','query');await new Promise(r=>setTimeout(r,0));
 mod.setAuthContext('other-synthetic',async()=>'fixture-token');resolve(new Response(JSON.stringify(fixture())));
 await assert.rejects(p,/active account or workspace changed/);
 mod.setAuthContext('synthetic-test',async()=>'fixture-token');
});

test('matching report semantics required even for independently digest-valid unsigned receipt',async()=>{
 const valid=fixture();
 valid.claims=[{statement:'USD 95,000',status:'UNRESOLVED',citation_ids:[1],cited_passage:'USD 95,000'},{statement:'USD 120,000',status:'UNRESOLVED',citation_ids:[2],cited_passage:'USD 120,000'}];
 valid.evidence=[{source:'Approved',filename:'approved.txt',passage:'USD 95,000',location:'1',score:1,citation_id:1},{source:'Draft',filename:'draft.txt',passage:'USD 120,000',location:'1',score:1,citation_id:2}];
 valid.contradictions=[{claim_a:'USD 95,000',claim_b:'USD 120,000',doc_a:'Approved',doc_b:'Draft',citation_ids:[1,2],severity:'HIGH'}];
 valid.response_status='PARTIAL';valid.answer_coverage=0.5;
 const reordered=rows=>rows.map(row=>Object.fromEntries(Object.entries(row).reverse()));
 const bindReceipt=(result,payloadChanges={})=>{
  receiptMutate(result,{claims:reordered(result.claims),evidence:reordered(result.evidence),discrepancies:reordered(result.contradictions),response_status:result.response_status,coverage:result.answer_coverage,...payloadChanges});
  result.review_receipt.sha256=createHash('sha256').update(result.review_receipt.payload_json).digest('hex');return result;
 };
 bindReceipt(valid);
 globalThis.fetch=async()=>new Response(frame(valid));assert.deepEqual(await mod.queryKnowledgeStream('fixture','query'),valid);
 globalThis.fetch=async()=>new Response(JSON.stringify(valid));assert.deepEqual(await mod.queryKnowledge('fixture','query'),valid);
 const malformed=[
  bindReceipt(structuredClone(valid),{evidence:[{...valid.evidence[0],passage:'USD 120,000'},valid.evidence[1]]}),
  bindReceipt(structuredClone(valid),{claims:[{...valid.claims[0],cited_passage:'USD 120,000'},valid.claims[1]]}),
  bindReceipt(structuredClone(valid),{discrepancies:[{...valid.contradictions[0],claim_a:'USD 120,000'}]}),
  bindReceipt(structuredClone(valid),{evidence:[...valid.evidence].reverse()}),
  bindReceipt(structuredClone(valid),{claims:[{...valid.claims[0],citation_ids:[2]},valid.claims[1]]}),
  bindReceipt(structuredClone(valid),{evidence:[{...valid.evidence[0],document_id:null},valid.evidence[1]]}),
  bindReceipt(structuredClone(valid),{undisplayed:'not a report field',discrepancies:[{...valid.contradictions[0],severity:'NOTICE'}]})
 ];
 for(const invalid of malformed){
  const digest=await verifyReceiptBytes(new TextEncoder().encode(JSON.stringify(invalid.review_receipt)),invalid.review_receipt.sha256,webcrypto);
  assert.equal(digest.status,'consistent','hash integrity is separate from displayed report identity');
  globalThis.fetch=async()=>new Response(frame(invalid));await assert.rejects(mod.queryKnowledgeStream('fixture','query'),/not confirmed/);
  globalThis.fetch=async()=>new Response(JSON.stringify(invalid));await assert.rejects(mod.queryKnowledge('fixture','query'),/not confirmed/);
 }
});

test('owned preview uses immutable fixed public offline cases without any network', async()=>{
 const {isOwnedReviewPreview,getOfflinePublicDemoCase}=await import('./offlinePublicDemo.js');
 const {createHash}=await import('node:crypto');
 assert.equal(isOwnedReviewPreview({hostname:'trustlens-b04dbew6c-topovistas-projects.vercel.app',protocol:'https:'}),true);
 assert.equal(isOwnedReviewPreview({hostname:'trustlens-git-review-trustlens-desk-r6-topovistas-projects.vercel.app',protocol:'https:'}),true);
 for(const hostname of ['trustlens-alpha.vercel.app','localhost','trustlens-test-other-projects.vercel.app'])
   assert.equal(isOwnedReviewPreview({hostname,protocol:'https:'}),false);
 assert.equal(isOwnedReviewPreview({hostname:'trustlens-test-topovistas-projects.vercel.app',protocol:'http:'}),false);
 const originalFetch=globalThis.fetch;
 globalThis.fetch=()=>{throw new Error('Offline fixture must not fetch');};
 try{
   for(const id of ['review','missing','unrelated']){
     const x=getOfflinePublicDemoCase(id);
     assert.equal(x.retrieval_mode,'FIXED_SYNTHETIC');
     const payload=JSON.parse(x.review_receipt.payload_json);
     assert.equal(payload.scope,'PUBLIC_SYNTHETIC');
     assert.equal(createHash('sha256').update(x.review_receipt.payload_json).digest('hex'),x.review_receipt.sha256);
     assert.deepEqual(new Set(payload.source_candidates.map(c=>c.document_id)),new Set(['demo-official','demo-draft']));
     x.answer='mutated';
     assert.notEqual(getOfflinePublicDemoCase(id).answer,'mutated');
   }
   for(const path of ['../workspaces','review?token=private','/api/demo/review','__proto__','constructor','REVIEW',null,{},'missing/'])
     assert.throws(()=>getOfflinePublicDemoCase(path),/Unknown demo case/);
   const abort=new AbortController();abort.abort();
   assert.throws(()=>getOfflinePublicDemoCase('review',abort.signal),/cancelled/);
   const config=JSON.parse(readFileSync(new URL('../../vercel.json',import.meta.url),'utf8'));
   assert.deepEqual(config.rewrites,[{source:'/(.*)',destination:'/index.html'}]);
 }finally{globalThis.fetch=originalFetch;}
});
