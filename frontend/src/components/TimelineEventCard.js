import React from 'react';

const h = React.createElement;
const present = value => typeof value === 'string' && value.trim() !== '';

// The timeline endpoint stores source sentence text as description and returns
// its joined document_title. A truncated title is not a verified quotation.
export default function TimelineEventCard({ event }) {
  const description = [event.description, event.event_description, event.summary, event.statement].find(present);
  const title = present(event.title) ? event.title : null;
  const source = [event.document_title, event.source_document].find(present);
  const date = [event.date_str, event.temporal_anchor].find(present);
  return h('article', { className: 'relative rounded-[18px] border border-white/[.09] bg-[#15172a] p-4' },
    h('span', { className: 'absolute -left-[31px] top-5 h-3 w-3 rounded-full border-2 border-[#0c0d1b] bg-[#a889ff] shadow-[0_0_15px_rgba(168,137,255,.7)]', 'aria-hidden': true }),
    h('span', { className: 'inline-flex rounded-full border border-[#7ee8ef]/25 bg-[#7ee8ef]/8 px-2 py-1 text-[10px] font-mono text-trust-cyan' }, date || 'Time anchor'),
    h('p', { className: 'mt-2 text-[11px] text-[#a1a4ba]' }, 'Extracted date mention · not a verified event'),
    description
      ? h('p', { className: 'mt-3 text-xs leading-6 text-[#e0e1eb] whitespace-pre-wrap break-words' }, description)
      : h('p', { className: 'mt-3 text-xs leading-6 text-[#e0e1eb]' }, title ? 'Stored title (source text unavailable): ' + title : 'No source text is available for this date mention.'),
    h('p', { className: 'mt-3 text-[10px] font-mono text-[#898ca2] break-words' }, source ? 'Source: ' + source : 'Source document title unavailable'),
    present(event.location_ref) ? h('p', { className: 'mt-1 text-[10px] font-mono text-[#898ca2]' }, 'Location: ' + event.location_ref) : null
  );
}
