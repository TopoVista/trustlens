import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const source=readFileSync(new URL('../api.js',import.meta.url),'utf8').replace('import.meta.env.VITE_API_URL','"http://fixture.invalid"');
const mod=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
test('new client never falls back to provider-capable legacy endpoint',async()=>{
 const seen=[]; globalThis.fetch=async(url)=>{seen.push(url);return new Response('',{status:404});};
 await assert.rejects(mod.queryKnowledgeStream('fixture','query'),/Provider-free review is unavailable/);
 assert.deepEqual(seen,['http://fixture.invalid/api/workspaces/fixture/query-local/stream']);
});
test('SSE rejects missing local mode and accepts explicit mode',async()=>{
 globalThis.fetch=async()=>new Response('event: result\ndata: {}\n\n');
 await assert.rejects(mod.queryKnowledgeStream('fixture','query'),/not confirmed/);
 globalThis.fetch=async()=>new Response('event: result\ndata: {"retrieval_mode":"LOCAL_HASH_V1"}\n\n');
 assert.equal((await mod.queryKnowledgeStream('fixture','query')).retrieval_mode,'LOCAL_HASH_V1');
});
test('nonstream rejects unknown mode',async()=>{
 globalThis.fetch=async()=>new Response('{"retrieval_mode":"REMOTE"}');
 await assert.rejects(mod.queryKnowledge('fixture','query'),/not confirmed/);
});
