import test from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { startRendererSession } from './rendererLifecycle.js';
import GraphDataTable, { graphTableRows } from '../components/graph/GraphDataTable.js';
import GraphErrorBoundary from '../components/graph/GraphErrorBoundary.js';

class Container extends EventTarget {
  children = [];
  cleared = 0;
  replaceChildren() { this.children = []; this.cleared++; }
}

function fixture(create, configure = () => {}) {
  const container = new Container();
  let fails = 0;
  const cleanup = startRendererSession({ container,
    create: () => create(container),
    configure,
    onFailure: () => fails++,
  });
  return { container, cleanup, failures: () => fails };
}

test('null WebGL constructor failure clears partially attached renderer children once', () => {
  const f = fixture(c => {
    c.children.push('partial canvas');
    throw new TypeError("Cannot read properties of null (reading 'blendFunc')");
  });
  assert.equal(f.failures(), 1);
  assert.deepEqual(f.container.children, []);
  f.cleanup();
  f.container.dispatchEvent(new Event('webglcontextlost'));
  assert.equal(f.failures(), 1);
  assert.equal(f.container.cleared, 1);
});

test('failed configuration kills initialized renderer and clears container', () => {
  let killed = 0;
  const f = fixture(c => { c.children.push('canvas'); return { kill() { killed++; } }; },
    () => { throw Error('initial reducer failed'); });
  assert.equal(killed, 1);
  assert.equal(f.failures(), 1);
  assert.deepEqual(f.container.children, []);
});

test('successful renderer keeps callbacks working and releases resources only on cleanup', () => {
  let killed = 0;
  let pick;
  const f = fixture(c => { c.children.push('canvas'); return { kill() { killed++; } }; },
    (_renderer, guard) => { pick = guard(node => node + '-selected'); });
  assert.equal(pick('n1'), 'n1-selected');
  assert.equal(f.failures(), 0);
  assert.equal(killed, 0);
  assert.deepEqual(f.container.children, ['canvas']);
  f.cleanup();
  f.cleanup();
  assert.equal(killed, 1);
  assert.equal(pick('stale'), undefined);
  assert.equal(f.failures(), 0);
});

test('callback error moves to fallback and stale callbacks cannot act', () => {
  let call;
  let killed = 0;
  let acted = 0;
  const f = fixture(() => ({ kill() { killed++; } }), (_renderer, guard) => {
    call = guard(() => { acted++; throw Error('render callback'); });
  });
  call(); call();
  assert.equal(acted, 1);
  assert.equal(killed, 1);
  assert.equal(f.failures(), 1);
});

test('context loss after initialization releases renderer and reports failure', () => {
  let killed = 0;
  const f = fixture(() => ({ kill() { killed++; } }));
  f.container.dispatchEvent(new Event('webglcontextlost'));
  assert.equal(killed, 1);
  assert.equal(f.failures(), 1);
  f.cleanup();
  assert.equal(killed, 1);
});

test('partial initialization that raises context loss before returning does not leak returned renderer', () => {
  let killed = 0;
  let configured = false;
  const f = fixture(c => {
    c.dispatchEvent(new Event('webglcontextlost'));
    c.children.push('late canvas');
    return { kill() { killed++; } };
  }, () => { configured = true; });
  assert.equal(configured, false);
  assert.equal(killed, 1);
  assert.deepEqual(f.container.children, []);
  assert.equal(f.failures(), 1);
});

test('cleanup still clears canvas when third-party renderer kill throws', () => {
  const f = fixture(c => { c.children.push('canvas'); return { kill() { throw Error('partial renderer'); } }; });
  f.cleanup();
  assert.equal(f.failures(), 0);
  assert.deepEqual(f.container.children, []);
});

const sampleNodes = [
  { id: 'n-a', label: 'Policy alpha', type: 'DOCUMENT' },
  { id: 'n-b', label: 'Reimbursement claim', type: 'CLAIM', status: 'SUPPORTED' },
];
const sampleEdges = [{ id: 'r-a', source: 'n-b', target: 'n-a', relation: 'SUPPORTED_BY' }];

test('fallback lists only actual unique nodes and relations with both endpoints', () => {
  const result = graphTableRows([...sampleNodes, sampleNodes[0], null, { id: 7 }], [
    ...sampleEdges, sampleEdges[0], { id: 'dangling', source: 'n-b', target: 'unknown' }, null
  ]);
  assert.equal(result.nodes.length, 2);
  assert.deepEqual(result.edges, sampleEdges);
  assert.deepEqual(graphTableRows(null, false).nodes, []);
});

test('manual table provides labelled records and relationship actions; no failure claim', () => {
  const html = renderToStaticMarkup(React.createElement(GraphDataTable, {
    nodes: sampleNodes, edges: sampleEdges, selectedNodeId: 'n-b', onSelectNode(){}, onSelectEdge(){}
  }));
  assert.match(html, /<caption class="sr-only">Nodes<\/caption>/);
  assert.match(html, /aria-pressed="true">Reimbursement claim/);
  assert.match(html, /SUPPORTED BY/);
  assert.doesNotMatch(html, /Visual graph unavailable/);
});

test('failure boundary state renders usable fallback instead of failing child', () => {
  const children = React.createElement('div', null, 'Visual renderer');
  const boundary = new GraphErrorBoundary({
    children,
    fallback: retry => React.createElement(GraphDataTable, {
      nodes: sampleNodes, edges: sampleEdges, rendererUnavailable: true, onRetry: retry
    }),
  });
  assert.equal(boundary.render(), children);
  boundary.state = GraphErrorBoundary.getDerivedStateFromError(new Error('render failed'));
  const html = renderToStaticMarkup(boundary.render());
  assert.match(html, /Visual graph unavailable/);
  assert.match(html, /Try visual graph again/);
  assert.match(html, /Policy alpha/);
  assert.doesNotMatch(html, /Visual renderer/);
});

test('table limits the number of rendered rows and provides pagination', () => {
  const nodes = Array.from({length: 55}, (_, i) => ({id: 'n-' + i, label: 'Record ' + i, type:'DOCUMENT'}));
  const html = renderToStaticMarkup(React.createElement(GraphDataTable, { nodes, edges: [] }));
  assert.match(html, /1–25 of 55/);
  assert.match(html, /Next nodes page/);
  assert.doesNotMatch(html, /Record 54/);
});
