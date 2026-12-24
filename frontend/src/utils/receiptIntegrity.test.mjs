import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash,webcrypto} from 'node:crypto';
import {verifyReceiptBytes,MAX_RECEIPT_BYTES} from './receiptIntegrity.js';
const payload={format:'trustlens/evidence-review/2',scope:'PUBLIC_SYNTHETIC',retrieval_scope:'RETRIEVED_CANDIDATES_ONLY',review_state:'UNREVIEWED',query:'预算？ ₹ 🧾',answer:'Reported ₹5000',claims:[],evidence:[],source_candidates:[],discrepancies:[],unknowns:[],assumptions:[]};
const bytes=x=>new TextEncoder().encode(JSON.stringify(x));
const make=x=>{const payload_json=JSON.stringify(x);return {payload_json,sha256:createHash('sha256').update(payload_json).digest('hex'),signature:null}};
const verify=(x,expected='')=>verifyReceiptBytes(bytes(x),expected,webcrypto);
test('exact UTF-8 fingerprint, independently known fingerprint and limits',async()=>{
 const r=make(payload);
 assert.equal((await verify(r)).status,'consistent');
 assert.equal((await verify(r,r.sha256)).independentMatch,true);
 assert.equal((await verify(r,'f'.repeat(64))).status,'mismatch');
 assert.equal((await verify(r,'xxx')).status,'invalid');
 assert.equal((await verifyReceiptBytes(new Uint8Array(MAX_RECEIPT_BYTES+1),'',webcrypto)).status,'invalid');
 assert.equal((await verifyReceiptBytes(Uint8Array.of(255),'',webcrypto)).status,'invalid');
});
test('tamper, changed hash is not authenticity, invalid scope/version/signature',async()=>{
 const r=make(payload), modified={...r,payload_json:r.payload_json.replace('5000','9000')};
 assert.equal((await verify(modified)).status,'mismatch');
 const forged=make({...payload,answer:'Reported ₹9000'});
 assert.equal((await verify(forged)).status,'consistent');assert.match((await verify(forged)).message,/authenticity is not established/);
 assert.equal((await verify(forged,r.sha256)).status,'mismatch');
 for(const x of [{...r,signature:'unsigned-looking'},make({...payload,scope:'UNKNOWN'}),make({...payload,format:'unknown'}),make({...payload,claims:{}}),{...r,payload_json:'\ud800'}]){
  assert.equal((await verify(x)).status,'invalid');
 }
 assert.equal((await verifyReceiptBytes(bytes(r),'',{})).status,'unavailable');
});
