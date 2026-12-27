import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { transformSync } from 'esbuild';
const require=createRequire(import.meta.url);
function loadComponent(relative){
  const source=readFileSync(new URL(relative,import.meta.url),'utf8');
  const {code}=transformSync(source,{loader:'jsx',format:'cjs'});
  const module={exports:{}};
  new Function('require','module','exports',code)(require,module,module.exports);
  return module.exports.default;
}
const QueryConsole=loadComponent('./QueryConsole.jsx');
const DocumentLibrary=loadComponent('./DocumentLibrary.jsx');
const render=(Component,props)=>renderToStaticMarkup(React.createElement(Component,props));
test('review composer has a matching accessible question label and native submit',()=>{
  const html=render(QueryConsole,{activeWorkspace:{id:'fixture',name:'Synthetic review'},onRunQuery:()=>{}});
  assert.match(html,/<label[^>]*for="tl-query-input"[^>]*>Question about your sources/);
  assert.match(html,/<textarea[^>]*id="tl-query-input"/);
  assert.match(html,/<button type="submit"[^>]*disabled=""[^>]*>Review evidence/);
  assert.match(html,/Local retrieval · no external model calls/);
  assert.match(html,/Find a contradiction/);
  assert.match(html,/Dictate locally/);
  assert.match(html,/On-device dictation unavailable; type instead/);
});
test('no workspace leaves all review controls disabled',()=>{
  const html=render(QueryConsole,{});
  assert.match(html,/<textarea[^>]*disabled=""/);
  assert.equal((html.match(/<button[^>]*disabled=""/g)||[]).length,6);
});
test('source record preserves title, exact identifier, authority and truthful unknown status',()=>{
  const html=render(DocumentLibrary,{activeWorkspace:{name:'Synthetic'},documents:[{id:'sample-123',title:'Travel Policy',authority_level:'OFFICIAL'}]});
  assert.match(html,/<h3>Travel Policy<\/h3>/);
  assert.match(html,/<code>sample-123<\/code>/);
  assert.match(html,/Declared authority<\/dt><dd>OFFICIAL/);
  assert.match(html,/Ingestion state<\/dt><dd>Not reported/);
  assert.match(html,/not independently verified/);
});
test('empty register says what to do next and does not invent a source',()=>{
  const html=render(DocumentLibrary,{documents:[]});
  assert.match(html,/role="status"/);
  assert.match(html,/No documents yet/);
  assert.doesNotMatch(html,/tl-register-row/);
});
