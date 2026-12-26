import test from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import TimelineEventCard from '../components/TimelineEventCard.js';

const render = event => renderToStaticMarkup(React.createElement(TimelineEventCard, { event }));

test('canonical timeline rows show both policy dates, source text and document names', () => {
  for (const [date, title] of [['2026-01-01', 'QA policy v1'], ['2026-02-01', 'QA policy v2']]) {
    const sentence = 'Synthetic QA policy dated ' + date;
    const html = render({ id: 'evt', date_str: date, description: sentence, title: sentence, document_title: title, event_description: 'alternate' });
    assert.ok(html.includes(sentence));
    assert.ok(html.includes('Source: ' + title));
    assert.ok(html.includes('not a verified event'));
    assert.ok(!html.includes('alternate'));
  }
});

test('missing or whitespace description is explicit and does not promote title into a verified quote', () => {
  const html = render({date_str:'2027',description:'   ',title:'Truncated text...',location_ref:'page 2'});
  assert.ok(html.includes('Stored title (source text unavailable): Truncated text...'));
  assert.ok(html.includes('Source document title unavailable'));
  assert.ok(html.includes('Location: page 2'));
  assert.ok(render({date_str:'2027'}).includes('No source text is available'));
});

test('legacy fields remain accepted and React treats source text as plain text', () => {
  const html = render({temporal_anchor:'2027',event_description:'<b>source</b>',source_document:'Legacy file'});
  assert.ok(html.includes('&lt;b&gt;source&lt;/b&gt;'));
  assert.ok(!html.includes('<b>source</b>'));
  assert.ok(html.includes('Source: Legacy file'));
});
