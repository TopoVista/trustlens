import React, { useState } from 'react';
import { Activity, ArrowUpRight, GitCompare, Search, ShieldAlert, TimerReset } from 'lucide-react';

const PROMPTS = [
  { label: 'Delivery deadline', query: 'What is the reported delivery deadline?', icon: TimerReset },
  { label: 'Approved budget', query: 'What is the approved budget?', icon: GitCompare },
  { label: 'Implementation status', query: 'Is actual implementation status known?', icon: ShieldAlert }
];

export default function QueryConsole({ onRunQuery, isLoading = false, progressMessage = null, activeWorkspace }) {
  const [query, setQuery] = useState('');
  const canQuery = Boolean(activeWorkspace?.id) && !isLoading;
  const submit = (event) => { event?.preventDefault(); if (query.trim() && canQuery) onRunQuery(query.trim()); };
  const usePrompt = (prompt) => { setQuery(prompt); };

  return <section className="tl-query"><div className="mb-5 flex flex-wrap items-end justify-between gap-3"><div><div className="editorial-kicker tl-status">Ask the record</div><p className="mt-1 text-sm font-semibold tracking-[-.025em] text-[#28251f]">Ask a specific question</p></div></div><form onSubmit={submit} className="tl-query-form"><span className="grid h-10 w-10 shrink-0 place-items-center rounded-[10px] bg-[var(--tl-paper-200)] tl-status"><Search className="h-4.5 w-4.5" /></span><input value={query} onChange={(event) => setQuery(event.target.value)} disabled={isLoading || !activeWorkspace?.id} placeholder={activeWorkspace ? `Ask about ${activeWorkspace.name}…` : 'Choose a workspace to ask a question'} className="tl-query-input" /><button disabled={!query.trim() || !canQuery} className="tl-primary inline-flex h-10 shrink-0 items-center gap-2 px-3 text-[11px] font-bold disabled:cursor-not-allowed disabled:opacity-40 sm:px-4">{isLoading ? <><span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-white/30 border-t-white" /><span className="hidden sm:inline">Verifying</span></> : <><span className="hidden sm:inline">Verify</span><ArrowUpRight className="h-4 w-4" /></>}</button></form><p className="mt-2 text-xs leading-5 text-trust-muted">Local keyword and feature-hash search; no external AI model calls. Paraphrases may be missed, so check cited passages and unresolved fields.</p>{isLoading && <p aria-live="polite" className="tl-progress"><Activity className="h-3.5 w-3.5 shrink-0 animate-pulse" /><span className="truncate">{progressMessage || 'Preparing the verification path.'}</span></p>}<p className="mt-4 text-xs text-trust-muted">Examples: add the project or entity name before verifying.</p><div className="mt-2 flex flex-wrap gap-2">{PROMPTS.map(({ label, query: prompt, icon: Icon }) => <button key={label} onClick={() => usePrompt(prompt)} disabled={!canQuery} className="tl-secondary inline-flex items-center gap-1.5 px-3 py-1.5 text-[10px] font-semibold disabled:cursor-not-allowed disabled:opacity-45"><Icon className="h-3 w-3 tl-status" />{label}</button>)}</div></section>;
}
