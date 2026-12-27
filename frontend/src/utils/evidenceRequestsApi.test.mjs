import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const source=readFileSync(new URL('../api.js',import.meta.url),'utf8').replace('import.meta.env.VITE_API_URL','"http://fixture.invalid"');
const mod=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
test('request uses same owner and signed token, no alternate destination',async()=>{
 mod.setAuthContext('alice',async()=> 'synthetic-token');
 globalThis.fetch=async(url,opts)=>{
  assert.equal(url,'http://fixture.invalid/api/workspaces/w%2F1/evidence-requests');
  assert.equal(opts.headers['x-user-id'],'alice');assert.equal(opts.headers.Authorization,'Bearer synthetic-token');
  assert.equal(opts.method,'POST');return new Response('{"id":"test"}');
 };
 assert.equal((await mod.evidenceRequestFetch('w/1','alice','',{id:'test'})).id,'test');
});
test('owner switch during token promise blocks outgoing request',async()=>{
 let release;mod.setAuthContext('alice',()=>new Promise(r=>release=r));let calls=0;globalThis.fetch=async()=>{calls++;};
 const request=mod.evidenceRequestFetch('w','alice');
 mod.setAuthContext('bob',async()=> 'bob-token');release('old-token');
 await assert.rejects(request,/Account changed/);assert.equal(calls,0);
});
test('missing configured token blocks and no cross-owner fallback',async()=>{
 mod.setAuthContext('alice',async()=>null);let calls=0;globalThis.fetch=async()=>{calls++;};
 await assert.rejects(mod.evidenceRequestFetch('w','alice'),/Sign in/);
 await assert.rejects(mod.evidenceRequestFetch('w','bob'),/Account changed/);assert.equal(calls,0);
});
test('owner switch after response blocks late data and aborted request',async()=>{
 mod.setAuthContext('alice',async()=> 'synthetic-token');
 globalThis.fetch=async()=>{mod.setAuthContext('bob',async()=> 'synthetic-bob');return new Response('{"private":"not returned"}');};
 await assert.rejects(mod.evidenceRequestFetch('w','alice'),/Account changed/);
 const c=new AbortController();c.abort();
 await assert.rejects(mod.evidenceRequestFetch('w','bob','',null,c.signal),/Account changed/);
});
