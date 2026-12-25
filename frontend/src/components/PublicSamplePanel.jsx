import React, { useEffect, useRef, useState } from 'react';
import { ArrowUpRight, FileText, ShieldCheck } from 'lucide-react';
import { getPublicDemoCase } from '../api';
import { getOfflinePublicDemoCase, isOwnedReviewPreview } from '../utils/offlinePublicDemo';
import AnswerContractPanel from './AnswerContractPanel';

const cases = [
  ['review','Inspect competing reports'],
  ['missing','Check a missing fact'],
  ['unrelated','Ask an unrelated question']
];

export default function PublicSamplePanel(){
  const offline = isOwnedReviewPreview();
  const [result,setResult] = useState(null);
  const [error,setError] = useState(null);
  const [active,setActive] = useState('review');
  const [loading,setLoading] = useState(false);
  const request = useRef(null);
  const run = async (id) => {
    request.current?.abort();
    const controller = new AbortController(); request.current=controller;
    setActive(id);setResult(null);setError(null);setLoading(true);
    try { const output=offline ? getOfflinePublicDemoCase(id,controller.signal) : await getPublicDemoCase(id,controller.signal); if(!controller.signal.aborted)setResult(output); }
    catch(e){ if(!controller.signal.aborted)setError(e.message); }
    finally{ if(!controller.signal.aborted)setLoading(false); }
  };
  useEffect(() => { run("review"); return () => request.current?.abort(); }, []);
  return <section id="synthetic-sample" className="tl-panel mt-5 overflow-hidden" aria-label="Try TrustLens using invented data">
    <div className="p-5 sm:p-7">
      <div className="editorial-kicker tl-status flex items-center gap-2"><ShieldCheck className="h-4 w-4"/>Read-only synthetic exercise</div>
      <h2 className="mt-2 text-xl font-semibold text-[#28251f]">Can you distinguish approval from a draft?</h2>
      <p className="mt-2 max-w-2xl text-sm text-[#6d665d]">Two invented source documents, three fixed questions. No account, upload, stored workspace or model calls are used. {offline ? 'This review preview displays immutable results recorded from the local public evidence engine, not a live API response.' : 'The result comes from the same source-evidence engine as the private review flow.'}</p>
      {offline && <p role="note" className="mt-2 text-sm font-semibold">Offline preview · fixed synthetic snapshot · live backend not tested</p>}
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <article className="rounded-xl border border-[var(--tl-line-300)] p-4">
          <h3 className="flex items-center gap-2 text-xs font-bold"><FileText className="h-4 w-4"/>Official memo · declared authority</h3>
          <p className="mt-2 text-sm leading-6">Atlas delivery deadline is 22 February 2027. Approved budget is USD 95,000.</p>
        </article>
        <article className="rounded-xl border border-[var(--tl-line-300)] p-4">
          <h3 className="flex items-center gap-2 text-xs font-bold"><FileText className="h-4 w-4"/>Working draft · medium authority</h3>
          <p className="mt-2 text-sm leading-6">Atlas delivery deadline is 15 February 2027. Proposed budget is USD 120,000.</p>
        </article>
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        {cases.map(([id,label]) => <button type="button" aria-pressed={active===id} key={id} onClick={()=>run(id)} className={`inline-flex items-center gap-2 rounded-full px-3 py-2 text-xs font-bold ${active===id?'tl-primary':'tl-secondary'}`}>{label}<ArrowUpRight className="h-3.5 w-3.5"/></button>)}
      </div>
      {loading && <p role="status" className="mt-3 text-xs">Reviewing these fixed source passages…</p>}
      {error && <p role="alert" className="mt-3 text-xs text-trust-red">{error}</p>}
    </div>
    <AnswerContractPanel key={active} data={result}/>
  </section>;
}
