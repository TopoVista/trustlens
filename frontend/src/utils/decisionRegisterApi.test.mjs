import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const source=readFileSync(new URL('../api.js',import.meta.url),'utf8').replace('import.meta.env.VITE_API_URL','"http://fixture.invalid"');
const mod=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
test('decision register is bounded to current owner and exact post body',async()=>{
  mod.setAuthContext('alice',async()=> 'synthetic-token');
  globalThis.fetch=async(url,opts)=>{
    assert.equal(url,'http://fixture.invalid/api/workspaces/w%2F1/decisions');
    assert.equal(opts.headers.Authorization,'Bearer synthetic-token');
    assert.equal(opts.headers['x-user-id'],'alice');
    assert.equal(opts.cache,'no-store');
    assert.equal(opts.method,'POST');
    assert.deepEqual(JSON.parse(opts.body),{confirmed:true});
    return new Response('{"id":"record"}');
  };
  assert.equal((await mod.decisionRegisterFetch('w/1','alice','',{confirmed:true})).id,'record');
});
test('account switch awaiting token prevents the outgoing request',async()=>{
  let release;let calls=0;mod.setAuthContext('alice',()=>new Promise(r=>release=r));
  globalThis.fetch=async()=>{calls++};
  const request=mod.decisionRegisterFetch('w','alice');
  mod.setAuthContext('bob',async()=> 'bob-token');release('old-token');
  await assert.rejects(request,/Account changed/);assert.equal(calls,0);
});
test('late account switch, missing token and arbitrary suffix fail closed',async()=>{
  mod.setAuthContext('alice',async()=>null);
  let calls=0;globalThis.fetch=async()=>{calls++};
  await assert.rejects(mod.decisionRegisterFetch('w','alice'),/Sign in/);
  await assert.rejects(mod.decisionRegisterFetch('w','alice','/../google-calendar'),/Unknown decision/);
  assert.equal(calls,0);
  mod.setAuthContext('alice',async()=> 'token');
  globalThis.fetch=async()=>{mod.setAuthContext('bob',async()=> 'token');return new Response('{}')};
  await assert.rejects(mod.decisionRegisterFetch('w','alice'),/Account changed/);
});
