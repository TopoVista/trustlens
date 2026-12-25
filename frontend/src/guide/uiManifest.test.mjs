import test from 'node:test';
import assert from 'node:assert/strict';
import { guideReply, resolveGuideTarget } from './uiManifest.js';

test('guide manifest only resolves declared, safe UI targets', () => {
  assert.equal(resolveGuideTarget('knowledge_map').action, 'navigateGraph');
  assert.equal(resolveGuideTarget('invented-control'), null);
});

test('guide returns a safe unknown-target fallback', () => {
  const reply = guideReply('Where is the imaginary delete everything action?', { documents: 1 });
  assert.equal(reply.target, null);
  assert.match(reply.text, /only point to controls/i);
});


// Guard the responsive query heading from accidental single-line clipping.
// Actual render/layout remains a separately verified browser gate.
import {readFileSync} from 'node:fs';
test('evidence query heading can wrap long questions instead of truncating',()=>{
  const source=readFileSync(new URL('../components/AnswerContractPanel.jsx',import.meta.url),'utf8');
  const match=source.match(/<h3 className="([^"]+)"[^>]*>{query}<\/h3>/);
  assert.ok(match,'the actual visible query heading exists');
  assert.match(match[1],/whitespace-normal/);
  assert.match(match[1],/overflow-wrap:anywhere/);
  assert.doesNotMatch(match[1],/(?:truncate|line-clamp|whitespace-nowrap)/);
});


test('review sheet preserves exact competing reports and honest scope',()=>{
  const source=readFileSync(new URL('../components/AnswerContractPanel.jsx',import.meta.url),'utf8');
  assert.match(source,/item\.claim_a/);
  assert.match(source,/item\.claim_b/);
  assert.match(source,/Report \{i===0\?'A':'B'\}/);
  assert.match(source,/not truth or confidence/);
  assert.match(source,/What remains uncertain/);
  assert.match(source,/complete source summary/i);
});

test('review sheet retains source navigation/provenance and unsigned receipt export',()=>{
  const source=readFileSync(new URL('../components/AnswerContractPanel.jsx',import.meta.url),'utf8');
  assert.match(source,/Open source excerpt/);
  assert.match(source,/el\.focus\(\)/);
  assert.match(source,/aria-pressed=\{tab===id\}/);
  assert.match(source,/aria-expanded=\{isOpen\}/);
  assert.match(source,/item\.chunk_sha256/);
  assert.match(source,/item\.span_start/);
  assert.match(source,/Back to comparisons/);
  assert.match(source,/Source details/);
  assert.match(source,/JSON\.stringify\(data\.review_receipt, null, 2\)/);
  assert.match(source,/unsigned digest can detect changes to included content; it does not prove authenticity/);
});

test('source differences separate notices from review-required discrepancies',()=>{
  const source=readFileSync(new URL('../components/AnswerContractPanel.jsx',import.meta.url),'utf8');
  assert.match(source,/LIFECYCLE_DIFFERENCE: 'Different lifecycle stages'/);
  assert.match(source,/LIFECYCLE_UNSPECIFIED: 'Lifecycle stage unspecified'/);
  assert.match(source,/item\.severity === 'NOTICE' \? 'Context notice' : 'Needs review'/);
  assert.match(source,/Source differences \$\{contradictions\.length\}/);
});
