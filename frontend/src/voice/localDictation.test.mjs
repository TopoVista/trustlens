import test from 'node:test';
import assert from 'node:assert/strict';
import {createLocalDictation,SPEECH_LIMIT_MS,CHECK_LIMIT_MS} from './localDictation.js';
function fixture(availability='available'){
 const instances=[],state=[],text=[],timers=new Map();let seq=0,flags=[];
 class Speech {
  static available(options){flags.push(options);return Promise.resolve(availability)}
  get processLocally(){return this.local}
  set processLocally(v){this.local=v}
  constructor(){instances.push(this)}
  start(){assert.equal(this.local,true);this.started=true}
  stop(){this.stopped=true}
  abort(){this.aborted=true}
 }
 const controller=createLocalDictation({Recognition:Speech,onState:x=>state.push(x),onTranscript:x=>text.push(x),schedule:(fn,ms)=>{timers.set(++seq,{fn,ms});return seq},unschedule:id=>timers.delete(id)});
 return {controller,instances,state,text,timers,flags};
}
const result=phrase=>({resultIndex:0,results:[Object.assign([{transcript:phrase}],{isFinal:true})]});
test('checks local availability before mic, accepts only final local transcript as draft',async()=>{
 const f=fixture();await f.controller.start();assert.deepEqual(f.flags,[{langs:['en-US'],processLocally:true}]);
 const r=f.instances[0];assert.equal(r.started,true);r.onresult(result('My question'));assert.deepEqual(f.text,[]);
 f.controller.stop();assert.equal(r.stopped,true);r.onend();assert.deepEqual(f.text,['My question']);assert.equal(f.timers.size,0);
});
test('unavailable, unsupported, or download-required never creates microphone',async()=>{
 for(const availability of ['downloadable','downloading','unavailable']){const f=fixture(availability);await f.controller.start();assert.equal(f.instances.length,0);assert.equal(f.text.length,0);}
 let called=false;class Remote {constructor(){called=true}}
 const c=createLocalDictation({Recognition:Remote});await c.start();assert.equal(called,false);
});
test('cancel and dispose abort and ignore stale events; no partial text is committed',async()=>{
 const f=fixture();await f.controller.start();const r=f.instances[0],late=r.onresult;
 r.onresult(result('discard'));f.controller.cancel();assert.equal(r.aborted,true);late(result('late'));assert.deepEqual(f.text,[]);
 await f.controller.start();f.instances[1].onresult(result('discard again'));f.controller.dispose();assert.equal(f.instances[1].aborted,true);assert.deepEqual(f.text,[]);assert.equal(f.timers.size,0);
});
test('deadline aborts and commits bounded final words; availability timeout ignores late start',async()=>{
 const f=fixture();await f.controller.start();const r=f.instances[0];r.onresult(result('draft'));const t=[...f.timers.values()][0];assert.equal(t.ms,SPEECH_LIMIT_MS);t.fn();assert.equal(r.aborted,true);assert.deepEqual(f.text,['draft']);
 let resolve;let created=0;let deadline;class Slow {static available(){return new Promise(r=>{resolve=r})}get processLocally(){return true}constructor(){created++}}
 const c=createLocalDictation({Recognition:Slow,schedule:(fn,ms)=>{assert.equal(ms,CHECK_LIMIT_MS);deadline=fn;return 1},unschedule:()=>{}});
 const waiting=c.start();deadline();resolve('available');await waiting;assert.equal(created,0);
});
test('error discards buffered text, duplicate start does not open another microphone',async()=>{
 const f=fixture();await f.controller.start();await f.controller.start();assert.equal(f.instances.length,1);
 const r=f.instances[0];r.onresult(result('do not commit'));r.onerror();assert.deepEqual(f.text,[]);assert.equal(r.aborted,true);assert.equal(f.timers.size,0);
});
