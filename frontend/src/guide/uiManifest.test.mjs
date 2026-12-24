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
