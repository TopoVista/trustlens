import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

// Import the exact pure controller, replacing only the unavailable React
// import in this dependency-free test host. No component is mounted here.
const source=readFileSync(new URL('./LocalDictation.jsx',import.meta.url),'utf8')
  .replace("import React, {useEffect, useRef, useState} from 'react';", 'const React={}; const useEffect=undefined,useRef=undefined,useState=undefined;');
const {createLocalDictation}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));

function fixture(availability='available') {
  const state={starts:0,aborts:0,options:null,texts:[],statuses:[],timer:null,clears:0};
  class Recognition {
    constructor(){this.processLocally=false;state.recognition=this;}
    static async available(options){state.options=options;return availability;}
    start(){assert.equal(this.processLocally,true);state.starts++;}
    abort(){state.aborts++;}
  }
  const controller=createLocalDictation({
    Recognition,onTranscript:text=>state.texts.push(text),onStatus:status=>state.statuses.push(status),
    schedule:(fn,ms)=>{assert.equal(ms,30000);state.timer=fn;return 1;},clear:()=>{state.clears++;}
  });
  return {controller,state};
}
test('local-only explicit start, final text and duplicate suppression',async()=>{
  const {controller,state}=fixture();
  assert.equal(state.starts,0);
  await controller.start();
  assert.deepEqual(state.options,{langs:['en-US'],processLocally:true});
  assert.equal(state.starts,1);
  const results=[Object.assign([{transcript:'  Atlas budget  '}],{isFinal:true})];
  state.recognition.onresult({resultIndex:0,results});
  state.recognition.onresult({resultIndex:0,results});
  assert.deepEqual(state.texts,['Atlas budget']);
  const late=state.recognition.onresult;
  controller.dispose();late({resultIndex:0,results});
  assert.equal(state.aborts,1);
  assert.deepEqual(state.texts,['Atlas budget']);
});
test('missing language pack never starts or downloads',async()=>{
  for(const availability of ['downloadable','downloading','unavailable']){
    const {controller,state}=fixture(availability);
    await controller.start();
    assert.equal(state.starts,0);
    assert.equal(state.statuses.at(-1),'unavailable');
  }
});
test('30-second maximum stops active local recognition',async()=>{
  const {controller,state}=fixture();
  await controller.start();state.timer();
  assert.equal(state.statuses.at(-1),'timeout');
  assert.equal(state.aborts,1);
});
test('disposal while availability is pending prevents late recognition',async()=>{
  let release, starts=0;
  class Recognition {
    constructor(){this.processLocally=false;}
    static available(){return new Promise(resolve=>{release=resolve;});}
    start(){starts++;}
  }
  const controller=createLocalDictation({Recognition,onTranscript:()=>assert.fail('no text'),onStatus:()=>{}});
  const pending=controller.start();controller.dispose();release('available');await pending;
  assert.equal(starts,0);
});
