import React, { useEffect, useId, useRef, useState } from 'react';
import { AlertTriangle, Download, ChevronDown, ChevronUp, FileText, GitBranch, GitCompare, HelpCircle, Layers, Quote, ShieldCheck } from 'lucide-react';
import { toConfidencePercent } from '../utils/confidence';
import './evidence-sheet.css';
import ReceiptIntegrityVerifier from './ReceiptIntegrityVerifier';
import {nextEvidenceAction} from '../utils/nextEvidenceAction';

function citationId(item, fallback) {
  return item?.citation_id ?? fallback;
}
function sourceName(item) {
  return item?.source || item?.document_title || item?.title || 'Document excerpt';
}
function sourcePassage(item) {
  return item?.passage || item?.snippet || item?.text || '';
}
function sourceAuthority(item) {
  return item?.authority_level || item?.authority || '';
}
function sourceMeta(item) {
  return [sourceAuthority(item) ? 'Declared ' + sourceAuthority(item) : null, item?.location].filter(Boolean).join(' · ');
}
function receiptMeta(receipt) {
  try {
    const payload = JSON.parse(receipt?.payload_json ?? '');
    return { candidates: Array.isArray(payload.source_candidates) ? payload.source_candidates.length : null, scope: payload.scope };
  } catch {
    return {};
  }
}
function conflictTitle(item) {
  const names = { VALUE_DISCREPANCY: 'Different reported values', PROPOSED_VS_REPORTED: 'Proposal versus reported value', REVISION_CANDIDATE: 'Possible revision', CONTEXT_REQUIRED: 'Context requires review', LIFECYCLE_DIFFERENCE: 'Different lifecycle stages', LIFECYCLE_UNSPECIFIED: 'Lifecycle stage unspecified' };
  return names[item.cause] || item.title || item.statement || 'Potential discrepancy';
}
function claimLabel(claim) {
  if (claim.scope === 'SOURCE_REPORT') return 'Source report';
  return String(claim.status || 'Unresolved').replaceAll('_', ' ');
}

export default function AnswerContractPanel({ data, onFocusGraph }) {
  const [tab, setTab] = useState('answer');
  const citationScope=useId();
  const [expanded, setExpanded] = useState(null);
  const [focusedCitation,setFocusedCitation]=useState(null);
  const returnToComparison=useRef(false);
  useEffect(()=>{
    returnToComparison.current=false;setTab('answer');setExpanded(null);setFocusedCitation(null);
  },[data?.query,data?.review_receipt?.sha256]);
  useEffect(()=>{
    if(tab==='evidence' && focusedCitation!==null){
      const el=document.getElementById(citationScope+'-answer-citation-'+focusedCitation);
      if(el){el.focus();el.scrollIntoView({block:'nearest'});}
    } else if(tab==='contradictions' && returnToComparison.current){
      returnToComparison.current=false;
      const el=document.getElementById(citationScope+'-comparison-heading');
      if(el){el.focus();el.scrollIntoView({block:'nearest'});}
    }
  },[tab,focusedCitation,citationScope]);
  if (!data) return null;

  const { query, intent, answer, confidence = 0, claims = [], evidence = [], contradictions = [], unknowns = [] } = data;
  const extractive = data.verification_mode === 'EXTRACTIVE_REPORT';
  const coverage = extractive ? Math.round((data.answer_coverage || 0) * 100) : null;
  const confidencePercent = toConfidencePercent(confidence);
  const supportedClaims = claims.filter((claim) => claim.status?.toUpperCase() === 'SUPPORTED').length;
  const meta=receiptMeta(data.review_receipt);
  const reviewLabel = data.response_status === 'INSUFFICIENT_EVIDENCE' ? 'Cannot determine' :
    data.response_status === 'PARTIAL' ? 'Review required' : extractive ? 'Evidence reported' : 'Answer review';
  const reviewTone = data.response_status === 'EVIDENCE_REPORTED' ? 'reported' : 'review';
  const nextAction=nextEvidenceAction(data);

  const exportReceipt = () => {
    if (!data.review_receipt) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(data.review_receipt, null, 2)], {type:'application/json'}));
    const link = document.createElement('a'); link.href=url; link.download='trustlens-evidence-review.json';
    document.body.appendChild(link); link.click(); link.remove();
    setTimeout(()=>URL.revokeObjectURL(url),0);
  };
  const showCitation = (id)=>{setFocusedCitation(id);setTab('evidence');};
  const knownCitation = id => evidence.some(e=>e.citation_id===id);
  const cite = (id, label) => knownCitation(id)
    ? <button type="button" className="tl-evidence-cite" aria-label={`Open source excerpt ${id}`} onClick={()=>showCitation(id)}>{label ?? `[${id}]`}</button>
    : <span>{label ?? (id ? `[${id}]` : 'Source excerpt')}</span>;
  const answerWithLinks = (answer || '').split(/(\[\d+\])/g).map((part,i)=>{
    const id=Number(part.slice(1,-1));
    return /^\[\d+\]$/.test(part)&&knownCitation(id)
      ? <React.Fragment key={i}>{cite(id,part)}</React.Fragment>
      : <React.Fragment key={i}>{part}</React.Fragment>;
  });

  const comparisons = () => <div className="tl-evidence-comparisons">
    {contradictions.map((item,index)=>{
      const idA=item.citation_ids?.[0],idB=item.citation_ids?.[1];
      const a=evidence.find(e=>e.citation_id===idA),b=evidence.find(e=>e.citation_id===idB);
      return <article key={item.id || index} className="tl-evidence-pair">
        <header className="tl-evidence-pair-head">
          <div><span className="tl-evidence-label">Comparison {String(index+1).padStart(2,'0')}{item.field ? ` · ${item.field}` : ''}</span><h5>{conflictTitle(item)}</h5></div>
          <span className={`tl-evidence-chip ${item.severity === 'NOTICE' ? 'reported' : 'review'}`}><AlertTriangle aria-hidden="true"/>{item.severity === 'NOTICE' ? 'Context notice' : 'Needs review'}</span>
        </header>
        <div className="tl-evidence-pair-grid">
          {[{item:a,id:idA,name:item.doc_a,passage:item.claim_a},{item:b,id:idB,name:item.doc_b,passage:item.claim_b}].map((source,i)=>
            <div className="tl-evidence-pair-source" key={i}>
              <span className="tl-evidence-label">Report {i===0?'A':'B'}</span>
              <h6>{source.name || (source.item && sourceName(source.item)) || 'Source excerpt'}</h6>
              {sourceMeta(source.item) && <p className="tl-evidence-meta">{sourceMeta(source.item)}</p>}
              <blockquote>{source.passage || sourcePassage(source.item) || 'No source passage available.'}</blockquote>
              {source.id!==undefined && cite(source.id,`Open excerpt [${source.id}]`)}
            </div>)}
        </div>
        {(item.explanation || item.detail || item.conflict_description || item.summary) && <p className="tl-evidence-pair-note">{item.explanation || item.detail || item.conflict_description || item.summary}</p>}
      </article>
    })}
  </div>;

  return (
    <section className="tl-evidence-sheet" aria-labelledby={`${citationScope}-review-heading`}>
      <header className="tl-evidence-header">
        <div className="tl-evidence-question">
          <div className="tl-evidence-label"><FileText aria-hidden="true"/>{extractive ? 'Evidence review sheet' : 'Answer review'}</div>
          <h3 className="mt-2 whitespace-normal break-words [overflow-wrap:anywhere] text-xl font-semibold tracking-[-.025em]" id={`${citationScope}-review-heading`}>{query}</h3>
        </div>
        <span className={`tl-evidence-chip ${reviewTone}`}><ShieldCheck aria-hidden="true"/>{reviewLabel}</span>
      </header>

      <div className="tl-evidence-brief">
        <dl className="tl-evidence-metrics">
          <div><dt>{extractive ? 'Recognized fields addressed' : 'Reported confidence'}</dt><dd>{extractive ? coverage : confidencePercent}<span>%</span></dd></div>
          <div><dt>{extractive ? 'Exact excerpts' : 'Linked claims'}</dt><dd>{extractive ? evidence.length : supportedClaims}<span>{extractive ? '' : `/${claims.length}`}</span></dd></div>
          <div><dt>Source differences</dt><dd>{contradictions.length}</dd></div>
        </dl>
        {extractive && <p className="tl-evidence-scope">This measures recognized question fields addressed by sources, not truth or confidence. {meta.candidates!==null && meta.candidates!==undefined ? `${meta.candidates} retrieved source candidate${meta.candidates===1?'':'s'}. ` : ''}Declared authority orders reports; it does not establish a prevailing value.</p>}
        {data.review_receipt && <div className="tl-evidence-receipt">
          <p><strong>Unreviewed evidence receipt</strong><span>Includes the query and excerpts. The unsigned digest can detect changes to included content; it does not prove authenticity.</span></p>
          <button type="button" className="tl-evidence-action" onClick={exportReceipt}><Download aria-hidden="true"/>Download receipt</button>
        </div>}
        {data.review_receipt && <ReceiptIntegrityVerifier key={data.review_receipt.sha256} />}
      </div>

      <nav className="tl-evidence-nav" aria-label="Evidence review views">
        {[['answer',extractive?'Evidence summary':'Synthesis',FileText],['claims',`Claims ${claims.length}`,ShieldCheck],['evidence',`Evidence ${evidence.length}`,Layers],...(contradictions.length?[['contradictions',`Source differences ${contradictions.length}`,GitCompare]]:[])].map(([id,label,Icon])=>
          <button type="button" aria-pressed={tab===id} key={id} onClick={()=>{setFocusedCitation(null);setTab(id);}}><Icon aria-hidden="true"/>{label}</button>)}
      </nav>

      {tab==='answer' && <div className="tl-evidence-view">
        {nextAction&&<aside className="tl-evidence-unknown"><HelpCircle aria-hidden="true"/><div><h4>{data.response_status === 'INSUFFICIENT_EVIDENCE' ? 'Cannot determine from the supplied sources' : 'Resolve the next evidence gap'}</h4><p>{nextAction}</p></div></aside>}
        {contradictions.length>0 && <><div className="tl-evidence-section-head"><h4>Compare reported values</h4><p>Review each quoted passage and its source before deciding.</p></div>{comparisons()}</>}
        {unknowns.length>0 && <aside className="tl-evidence-unknown"><HelpCircle aria-hidden="true"/><div><h4>What remains uncertain</h4><ul>{unknowns.map((item,index)=><li key={index}>{typeof item==='string'?item:item.summary || item.question}</li>)}</ul></div></aside>}
        {contradictions.length>0 ?
          <details className="tl-evidence-original"><summary>Complete source summary</summary><div className="tl-evidence-answer">{answer?answerWithLinks:'No grounded conclusion could be synthesized.'}</div></details> :
          <div className="tl-evidence-answer"><h4>{extractive?'What the sources report':'What the evidence supports'}</h4><p>{answer?answerWithLinks:'No grounded conclusion could be synthesized from the available evidence.'}</p></div>}
        {intent && <p className="tl-evidence-meta">Analysis intent: {intent}</p>}
      </div>}

      {tab==='claims' && <div className="tl-evidence-view">
        <div className="tl-evidence-section-head"><h4>Reported claims</h4><p>Expand a claim to inspect its linked passage.</p></div>
        {!claims.length ? <EmptyState text="This answer did not produce any atomic claims to inspect."/> : claims.map((claim,index)=>{
          const isOpen=expanded===index;
          return <article key={claim.id||index} className="tl-evidence-claim">
            <button type="button" aria-expanded={isOpen} aria-controls={`${citationScope}-claim-${index}`} onClick={()=>setExpanded(isOpen?null:index)} className="tl-evidence-claim-toggle">
              <span><strong>{claim.claim_text||claim.statement||'Untitled claim'}</strong><small>{claim.source_document||'Workspace source'}{claim.authority?` · Declared ${claim.authority}`:''}</small><small className="tl-evidence-claim-kind">{claimLabel(claim)}</small></span>{isOpen?<ChevronUp aria-hidden="true"/>:<ChevronDown aria-hidden="true"/>}
            </button>
            <div className="tl-evidence-claim-detail" hidden={!isOpen} id={`${citationScope}-claim-${index}`}><span className="tl-evidence-label">Linked evidence</span><blockquote>{claim.cited_passage||claim.evidence?.[0]?.exact_passage||claim.supporting_evidence||'No evidence passage is available.'}</blockquote>
              <p className="tl-evidence-meta">{claim.scope==='SOURCE_REPORT'?'Exact excerpt, not independently verified':`${toConfidencePercent(claim.confidence)}% reported match`}</p>
              <div className="tl-evidence-inline-actions">{(claim.citation_ids||[]).map(id=><React.Fragment key={id}>{cite(id,`Open excerpt [${id}]`)}</React.Fragment>)}{onFocusGraph&&<button type="button" className="tl-evidence-action secondary" onClick={()=>onFocusGraph(claim)}><GitBranch aria-hidden="true"/>Open in map</button>}</div>
            </div>
          </article>
        })}
      </div>}

      {tab==='evidence' && <div className="tl-evidence-view">
        <div className="tl-evidence-section-head"><h4>Exact source passages</h4><p>Open source details to inspect document and chunk identifiers, original offsets and fingerprint.</p>{focusedCitation!==null&&contradictions.length>0&&<button type="button" className="tl-evidence-action secondary" onClick={()=>{returnToComparison.current=true;setFocusedCitation(null);setTab('contradictions');}}>Back to comparisons</button>}</div>
        {!evidence.length?<EmptyState text="No source passages were returned for this answer."/>:evidence.map((item,index)=>{
          const id=citationId(item,index+1);
          return <article key={item.id||id} id={`${citationScope}-answer-citation-${id}`} tabIndex={-1} className={`tl-evidence-source ${focusedCitation===id?'is-focused':''}`}>
            <header><div><span className="tl-evidence-label"><Quote aria-hidden="true"/>Excerpt {id}</span><h5>{sourceName(item)}</h5>{sourceMeta(item)&&<p className="tl-evidence-meta">{sourceMeta(item)}</p>}</div></header>
            <blockquote>{sourcePassage(item)||'No passage preview available.'}</blockquote>
            {item.document_id||item.chunk_id||item.chunk_sha256||Number.isInteger(item.span_start)?<details className="tl-evidence-provenance"><summary>Source details</summary><dl>
              {item.filename&&<><dt>File</dt><dd>{item.filename}</dd></>}
              {item.document_id&&<><dt>Document ID</dt><dd>{item.document_id}</dd></>}
              {item.chunk_id&&<><dt>Chunk ID</dt><dd>{item.chunk_id}</dd></>}
              {Number.isInteger(item.span_start)&&Number.isInteger(item.span_end)&&<><dt>Chunk character span</dt><dd>[{item.span_start}, {item.span_end})</dd></>}
              {item.chunk_sha256&&<><dt>Chunk SHA-256</dt><dd>{item.chunk_sha256}</dd></>}
            </dl></details>:null}
          </article>
        })}
      </div>}
      {tab==='contradictions' && <div className="tl-evidence-view"><div className="tl-evidence-section-head"><h4 id={`${citationScope}-comparison-heading`} className="tl-evidence-return-heading" tabIndex={-1}>Compare reported values</h4><p>Different source reports are not an independent factual verdict.</p></div>{comparisons()}</div>}
    </section>
  );
}

function EmptyState({text}){
  return <div className="tl-evidence-empty"><AlertTriangle aria-hidden="true"/><p>{text}</p></div>;
}
