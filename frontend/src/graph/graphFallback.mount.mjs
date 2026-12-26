// Optional mounted React acceptance harness. It deliberately uses a DOM fixture,
// not an actual GPU. Install jsdom separately for this harness or provide its
// existing module location via NODE_PATH; it is not a production dependency.
// Run: node --test src/graph/graphFallback.mount.mjs
import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import React, { act, useEffect, useRef, useState } from 'react';
import GraphDataTable from '../components/graph/GraphDataTable.js';
import GraphErrorBoundary from '../components/graph/GraphErrorBoundary.js';
import { startRendererSession } from './rendererLifecycle.js';

const { JSDOM } = createRequire(import.meta.url)('jsdom');
const h = React.createElement;
const nodes = [{ id: 'n0', label: 'Source report', type:'DOCUMENT' }, ...Array.from({length:29}, (_, i) => ({ id:'n'+(i+1), label:'Claim '+(i+1), type:'CLAIM' }))];
const edges = [{ id:'e0', source:'n1', target:'n0', relation:'SUPPORTED_BY' }];

function Probe({ mode, onVisualPick }) {
  const holder=useRef(null);
  const [failed, setFailed]=useState(false);
  if (mode === 'render' || failed) throw new Error('Synthetic graph renderer failure');
  useEffect(() => startRendererSession({
    container:holder.current,
    create() {
      const canvas = document.createElement('canvas');
      holder.current.appendChild(canvas);
      if (mode === 'init') throw new TypeError("Cannot read properties of null (reading 'blendFunc')");
      return { kill(){} };
    },
    configure() {},
    onFailure() { setFailed(true); },
  }), []);
  return h('section', null, h('div', { ref:holder, 'data-testid':'visual-holder' }), h('button', { onClick:onVisualPick }, 'Select visual node'));
}

test('mounted React workspace remains visible on renderer/init/context-loss/render failures and supports list actions', async () => {
  const dom = new JSDOM('<div id="root"></div>', { url:'https://synthetic.invalid/' });
  global.window = dom.window;
  global.document = dom.window.document;
  global.IS_REACT_ACT_ENVIRONMENT = true;
  const {createRoot}=await import('react-dom/client');
  const container=document.getElementById('root');
  const root=createRoot(container);
  const picks=[];
  let visualPicks=0;
  let mode='init';
  const fallback=retry=>h(GraphDataTable,{
    nodes,edges,onSelectNode:id=>picks.push(id),onSelectEdge:id=>picks.push(id),
    rendererUnavailable:true,onRetry:retry,
  });
  function Workspace({ scenario }) {
    return h('main', null,h('header', null,'Workspace header'),h('nav',null,'Timeline switch'),
      h(GraphErrorBoundary,{key:scenario,fallback},h(Probe,{mode,onVisualPick:()=>visualPicks++})));
  }
  const errors=[];
  const originalError=console.error;
  console.error=(...args)=>errors.push(args.map(String).join(' '));
  const click=async button=>{ assert.ok(button); await act(async()=>button.click()); };
  try {
    await act(async()=>root.render(h(Workspace,{scenario:1})));
    assert.match(container.textContent,/Workspace header/);
    assert.match(container.textContent,/Timeline switch/);
    assert.match(container.textContent,/Visual graph unavailable/);
    assert.equal(container.querySelectorAll('canvas').length,0);
    await click([...container.querySelectorAll('button')].find(b=>b.textContent==='Claim 1'));
    await click([...container.querySelectorAll('button')].find(b=>b.textContent==='SUPPORTED BY'));
    assert.deepEqual(picks,['n1','e0']);
    await click(container.querySelector('button[aria-label="Next nodes page"]'));
    assert.match(container.textContent,/Claim 29/);
    mode='success';
    // The fallback's explicit retry remounts the child with the current props;
    // include a new render of the workspace so its closure observes the mode.
    await act(async()=>root.render(h(Workspace,{scenario:1})));
    await click([...container.querySelectorAll('button')].find(b=>b.textContent==='Try visual graph again'));
    assert.equal(container.querySelectorAll('canvas').length,1);
    assert.doesNotMatch(container.textContent,/Visual graph unavailable/);
    await click([...container.querySelectorAll('button')].find(b=>b.textContent==='Select visual node'));
    assert.equal(visualPicks,1);
    // A GPU context loss must show the fallback without losing workspace UI.
    await act(async()=>container.querySelector('canvas').dispatchEvent(new dom.window.Event('webglcontextlost')));
    assert.match(container.textContent,/Visual graph unavailable/);
    assert.match(container.textContent,/Workspace header/);
    assert.equal(container.querySelectorAll('canvas').length,0);
    mode='render';
    await act(async()=>root.render(h(Workspace,{scenario:2})));
    assert.match(container.textContent,/Visual graph unavailable/);
    assert.match(container.textContent,/Timeline switch/);
    assert.ok(errors.some(e=>e.includes('Synthetic graph renderer failure')));
  } finally {
    console.error=originalError;
    await act(async()=>root.unmount());
    dom.window.close();
    delete global.window; delete global.document; delete global.IS_REACT_ACT_ENVIRONMENT;
  }
});
