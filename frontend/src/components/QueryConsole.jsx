import React, { useState } from 'react';
import LocalDictation from '../voice/VoiceDraftControl.js';
import { Activity, ArrowUpRight, GitCompare, Search, ShieldAlert, Sparkles, TimerReset } from 'lucide-react';

const PROMPTS = [
  { label: 'Find a contradiction', query: 'Are there any conflicting dates or budget numbers across documents?', icon: GitCompare },
  { label: 'Check a claim', query: 'Which statements in this workspace have the strongest supporting evidence?', icon: Sparkles },
  { label: 'Find gaps', query: 'Audit this workspace for blind spots and unsupported assertions.', icon: ShieldAlert },
  { label: 'Build a timeline', query: 'What is the chronological timeline of key events and milestones?', icon: TimerReset }
];

export default function QueryConsole({ onRunQuery, isLoading = false, progressMessage = null, activeWorkspace }) {
  const [query, setQuery] = useState('');
  const canQuery = Boolean(activeWorkspace?.id) && !isLoading;
  const submit = (event) => { event?.preventDefault(); if (query.trim() && canQuery) onRunQuery(query.trim()); };
  const usePrompt = (prompt) => { setQuery(prompt); if (canQuery) onRunQuery(prompt); };

  return <section className="tl-query" aria-labelledby="tl-query-label"><h2 id="tl-query-label">Ask the evidence</h2><p className="tl-query-hint">Ask in plain language or choose a review below.</p><form onSubmit={submit} className="tl-query-form"><label className="sr-only" htmlFor="tl-query-input">Question about your sources</label><textarea id="tl-query-input" rows={3} value={query} onChange={event => setQuery(event.target.value)} disabled={isLoading || !activeWorkspace?.id} placeholder={activeWorkspace ? 'What changed, and what evidence supports it?' : 'Choose a workspace to ask a question'} className="tl-query-input" /><LocalDictation key={activeWorkspace?.id||"no-workspace"} disabled={!canQuery} onTranscript={text=>setQuery(prev=>(prev.trim()?prev.trim()+" ":"")+text)}/><div className="tl-query-bottom"><span>Local retrieval · no external model calls</span><button type="submit" disabled={!query.trim() || !canQuery} className="tl-primary">{isLoading ? 'Reviewing…' : 'Review evidence'} <ArrowUpRight aria-hidden="true" size={17}/></button></div></form><p className="tl-query-note">Keyword and feature-hash search can miss paraphrases. Check the original passages and unresolved fields.</p>{isLoading && <p role="status" aria-live="polite" className="tl-progress"><Activity className="h-3.5 w-3.5 shrink-0 animate-pulse" /><span>{progressMessage || 'Preparing the verification path.'}</span></p>}<div className="tl-review-starters"><span>Start a review</span>{PROMPTS.map(({label,query:prompt,icon:Icon})=><button type="button" key={label} onClick={()=>usePrompt(prompt)} disabled={!canQuery}><Icon aria-hidden="true" size={16}/>{label}<ArrowUpRight aria-hidden="true" size={14}/></button>)}</div></section>;
}
