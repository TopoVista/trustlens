import React,{useRef,useState} from 'react';
import {ArrowUpRight,ArrowRight,BookOpen,ChevronDown,Download,FileText,GitBranch,Layers,LockKeyhole,Plus,Search,ShieldCheck,Trash2,Upload,AlertCircle} from 'lucide-react';
import {investigate,SAMPLE,LIMIT} from './engine.js';
import {BRIEFS,makeInquiry,REVIEW_OPTIONS,EMPTY_REVIEW,makeDecisionDossier,reviewProgress,decisionSummary} from './decisionDossier.js';
import FollowupPlan from './FollowupPlan.jsx';
import DecisionMemo from './DecisionMemo.jsx';
import EvidenceHandoff from './EvidenceHandoff.jsx';
import SourceRevisionDesk from './SourceRevisionDesk.jsx';
import {captureBaseline,REVISION_EXAMPLE} from './sourceRevision.js';
import './research.css';

const statusLabels={competing:'Competing reports',reported:'Direct report found',review:'Needs more evidence',unresolved:'No direct evidence'};
const empty=()=>[{title:'Source 1',text:''}];
function fileDownload(data,filename='trustlens-investigation.json',type='application/json'){
 const url=URL.createObjectURL(new Blob([type==='application/json'?JSON.stringify(data,null,2):data],{type}));
 const a=document.createElement('a');a.href=url;a.download=filename;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),0);
}
export default function ResearchDesk({onPrivateWorkspace}){
 const [documents,setDocuments]=useState(empty),[question,setQuestion]=useState(''),[result,setResult]=useState(null),[error,setError]=useState(''),[selected,setSelected]=useState(1),[citation,setCitation]=useState(null),[synthetic,setSynthetic]=useState(false),[busy,setBusy]=useState(false),[expanded,setExpanded]=useState(0);
 const [brief,setBrief]=useState('service'),[subject,setSubject]=useState(''),[reviews,setReviews]=useState({});
 const [runId,setRunId]=useState(0),[revisionDesk,setRevisionDesk]=useState(null),[ticket,setTicket]=useState(null);
 const revision=useRef(0),focus=useRef(null);
 function invalidate(){setTicket(null);revision.current++;setReviews({});setResult(null);setCitation(null);setError('');setSynthetic(false)}
 function editDoc(i,key,value){invalidate();setDocuments(d=>d.map((doc,n)=>n===i?{...doc,[key]:value}:doc))}
 function remove(i){invalidate();setDocuments(d=>d.filter((_,n)=>n!==i));setExpanded(null)}
 function add(){invalidate();setExpanded(documents.length);setDocuments(d=>[...d,{title:'Source '+(d.length+1),text:''}])}
 async function load(e){
  const files=[...(e.target.files||[])];e.target.value='';if(!files.length)return;
  const token=++revision.current;setError('');setBusy(true);
  try{
   const active=documents.filter(d=>d.text.trim());if(active.length+files.length>LIMIT.documents)throw Error('Use no more than 20 documents.');
   if(files.some(f=>f.size>160000||! /\.(txt|md|csv|json)$/i.test(f.name)))throw Error('Choose .txt, .md, .csv or .json files with at most 160 KB each.');
   const loaded=await Promise.all(files.map(async f=>({title:f.name.slice(0,160),text:await f.text()})));
   if(token!==revision.current)return;
   if(loaded.some(d=>!d.text.trim()||d.text.length>LIMIT.source)||[...active,...loaded].reduce((n,d)=>n+d.text.length,0)>LIMIT.characters)throw Error('Each source may contain up to 40,000 characters; total limit 180,000.');
   setTicket(null);setDocuments([...active,...loaded]);setExpanded(null);setReviews({});setResult(null);setCitation(null);setSynthetic(false);
  }catch(err){if(token===revision.current)setError(err.message)}finally{setBusy(false)}
 }
 function execute(d,q,sample=false,retainedTicket=null){
  setTicket(retainedTicket);
  setError('');setResult(null);setCitation(null);setReviews({});
  try{const next=investigate(d,q);setRunId(id=>id+1);setResult(next);setSelected(1);setSynthetic(sample);requestAnimationFrame(()=>{focus.current?.focus({preventScroll:true});if(window.innerWidth<720)focus.current?.closest('.research-result')?.scrollIntoView({block:'start',behavior:'auto'})});}
  catch(err){setError(err.message)}
 }
 function sample(){revision.current++;const d=SAMPLE.documents.map(x=>({...x}));setDocuments(d);setExpanded(null);setQuestion(SAMPLE.question);execute(d,SAMPLE.question,true)}
 function reset(){invalidate();setDocuments(empty());setExpanded(0);setQuestion('')}
 const facet=result?.facets.find(f=>f.id===selected);
 const byId=id=>result?.citations.find(c=>c.id===id);
 const chosen=citation?byId(citation):null;
 const openCitation=id=>{setCitation(id);requestAnimationFrame(()=>document.getElementById('research-citation')?.focus({preventScroll:true}))};
 const goQuestion=id=>{setSelected(id);setCitation(null);requestAnimationFrame(()=>{const heading=document.getElementById('research-active-question');heading?.focus({preventScroll:true});heading?.scrollIntoView({block:'start',behavior:'auto'})})};
 const openPlan=()=>{const el=document.querySelector('.followup-plan');if(el){el.open=true;const control=el.querySelector('summary');control?.focus({preventScroll:true});el.scrollIntoView({block:'start',behavior:'auto'})}};
 const sourceCount=documents.filter(d=>d.text.trim()).length;
 const briefChoice=BRIEFS.find(b=>b.id===brief);
 const review=facet?(reviews[facet.id]||EMPTY_REVIEW):EMPTY_REVIEW;
 const progress=result?reviewProgress(result,reviews):null;
 const updateReview=(key,value)=>setReviews(prev=>({...prev,[facet.id]:{...EMPTY_REVIEW,...prev[facet.id],[key]:value}}));
 const useBrief=()=>{try{const next=makeInquiry(brief,subject);invalidate();setQuestion(next)}catch(e){setError(e.message)}};
 const exportDecision=(asText)=>{const dossier=makeDecisionDossier(result,reviews,synthetic);if(asText)fileDownload(decisionSummary(dossier),'trustlens-decision-dossier.txt','text/plain');else fileDownload(dossier,'trustlens-decision-dossier.json')};
 const startRevision=(example=false)=>{try{const baseline=example?captureBaseline({...REVISION_EXAMPLE,synthetic:true}):captureBaseline({documents,question,result,reviews,synthetic});setRevisionDesk({baseline,preset:example?REVISION_EXAMPLE:null});setError('')}catch(e){setError(e.message)}};
 const applyRevision=next=>{revision.current++;const d=next.documents.map(x=>({...x}));setDocuments(d);setQuestion(next.question);setExpanded(null);setRevisionDesk(null);execute(d,next.question,next.synthetic)};
 if(revisionDesk)return <section className="research-desk"><SourceRevisionDesk baseline={revisionDesk.baseline} preset={revisionDesk.preset} onBack={()=>setRevisionDesk(null)} onApply={applyRevision} onDownload={fileDownload}/></section>;
 return <section className="research-desk" aria-labelledby="research-title">
   <header className="research-titlebar">
     <div><h1 id="research-title">Evidence workbench</h1><p>Review competing reports, locate source excerpts and record the next decision.</p></div>
     <div className="research-title-actions"><span className="research-mode"><LockKeyhole size={14}/> Local extractive mode</span><button className="research-secondary" type="button" onClick={onPrivateWorkspace}>Private workspace <ArrowUpRight size={15}/></button><button className="research-secondary" type="button" onClick={()=>startRevision(true)} disabled={busy}>Service policy change example <GitBranch size={15}/></button><button className="research-primary" type="button" onClick={sample} disabled={busy}>Run sample <ArrowRight size={15}/></button></div>
   </header>

   <div className="research-workspace">
     <aside className="research-sources" aria-label="Investigation sources">
       <div className="research-panel-head"><div><h2>Sources</h2></div><span className="research-count">{sourceCount} / {LIMIT.documents}</span></div>
       <p>Paste or import text. No external upload in this mode.</p>
       <label className="research-upload"><Upload size={16}/> Add text files<input type="file" aria-label="Add text files" accept=".txt,.md,.csv,.json" multiple onChange={load} disabled={busy}/></label>
       <div className="research-source-list">{documents.map((d,i)=><details className="research-source" key={i} open={expanded===i}><summary onClick={e=>{e.preventDefault();setExpanded(x=>x===i?null:i)}}><FileText size={15}/><span>{d.title||'Untitled source'}<small>{d.text.length?d.text.length.toLocaleString()+' chars':'Empty draft'}</small></span><ChevronDown size={15}/></summary><div className="research-source-edit"><label>Title<input aria-label={`Source ${i+1} title`} value={d.title} maxLength={160} onChange={e=>editDoc(i,'title',e.target.value)}/></label><label>Source text<textarea aria-label={`Source ${i+1} text`} rows={7} value={d.text} maxLength={LIMIT.source} onChange={e=>editDoc(i,'text',e.target.value)}/></label><button type="button" className="research-remove" onClick={()=>remove(i)}><Trash2 size={14}/>Remove source</button></div></details>)}</div>
       <button type="button" className="research-secondary" disabled={documents.length>=LIMIT.documents||busy} onClick={add}><Plus size={15}/> Add source manually</button>
       <p className="research-small">20 documents · 180,000 characters total. Text inputs only; use private workspace for supported hosted files.</p>
     </aside>
     <div className="research-main">
       <section className="research-question"><div className="research-panel-head"><div><h2>Research question</h2></div><button type="button" className="research-link" onClick={reset}>Clear draft</button></div>
         <details className="research-inquiry-edit" open={!result}><summary>{result?'Edit inquiry (changes clear review notes)':'Compose an inquiry'}</summary><details className="research-brief"><summary>Start with a decision brief</summary><p>Choose a reusable inquiry for company decisions. It fills the editable question; it does not claim the sources contain all answers.</p><div className="research-review-grid"><label>Brief<select value={brief} onChange={e=>setBrief(e.target.value)}>{BRIEFS.map(b=><option key={b.id} value={b.id}>{b.label}</option>)}</select></label><label>Service or project name<input value={subject} maxLength={80} placeholder="e.g. Atlas" onChange={e=>setSubject(e.target.value)}/></label></div><p>{briefChoice.description} Suggested evidence: {briefChoice.sourceGuide}.</p><button type="button" className="research-secondary" onClick={useBrief} disabled={busy}>Replace question with brief</button></details>
         <form onSubmit={e=>{e.preventDefault();execute(documents,question)}}><label htmlFor="research-question-input">Research question or separate subquestions</label><textarea id="research-question-input" rows={4} value={question} maxLength={1600} onChange={e=>{invalidate();setQuestion(e.target.value)}} placeholder={'What does the source record say about Atlas retention?\nWhat is its recovery objective?\nHas it been independently audited?'}/><div className="research-form-footer"><span>Up to six questions, one per line or separated by “?”.</span><button type="submit" className="research-primary" disabled={!question.trim()||!sourceCount||busy}>Investigate <ArrowUpRight size={15}/></button></div></form>
         </details>{error&&<div role="alert" className="research-error"><AlertCircle size={16}/>{error}</div>}
       </section>
       {!result?<section className="research-empty"><h2>Your research will appear here.</h2><p>Expect source excerpts with character locations, actual retrieval actions, reported differences and open questions. A search hit is not proof.</p><div className="research-empty-line"><BookOpen size={17}/> Load the sample to explore the full evidence loop.</div></section>:<section className="research-result" aria-labelledby="research-result-title">
         <div className="research-panel-head"><div>{synthetic&&<span className="research-synthetic">Synthetic sample</span>}<h2 id="research-result-title" ref={focus} tabIndex={-1}>Investigation dossier</h2><p>{result.stats.passages} indexed passages · {result.stats.sources} source documents</p></div><div className="revision-dossier-actions"><button type="button" className="research-secondary" disabled={busy} onClick={()=>startRevision(false)}><GitBranch size={15}/> Capture baseline &amp; compare</button><button type="button" className="research-secondary" onClick={()=>fileDownload(result)}><Download size={15}/> Export report</button></div></div>
         <DecisionMemo result={result} reviews={reviews} synthetic={synthetic} onDownload={fileDownload} onQuestion={goQuestion} onPlan={openPlan}/>
         <div className="research-summary"><div><span>Direct reports</span><strong>{result.stats.reported}</strong></div><div className="research-attention"><span>Competing reports</span><strong>{result.stats.competing}</strong></div><div><span>Need more evidence</span><strong>{result.stats.unresolved}</strong></div></div>
         <p className="research-small">Counts describe the local retrieval outcome, not factual accuracy or certainty. No generative model is connected in this mode.</p>
         <section className="research-dossier-controls" aria-label="Human review progress"><div><strong>{progress.reviewed} / {progress.total} questions marked · {progress.followups} follow-ups or escalations</strong><p>Review is a human annotation, not a source verification or approval. Export contains source excerpts and notes; check confidentiality before sharing.</p></div><div className="research-actions"><button className="research-secondary" type="button" onClick={()=>exportDecision(false)}>Decision JSON</button><button className="research-secondary" type="button" onClick={()=>exportDecision(true)}>Copy-ready text file</button></div></section>
         {progress.followups>0&&<details className="research-followups"><summary>Open follow-up list ({progress.followups})</summary><ul>{result.facets.filter(f=>['followup','blocked'].includes(reviews[f.id]?.disposition)).map(f=><li key={f.id}><button type="button" className="research-link" onClick={()=>{setSelected(f.id);setCitation(null)}}>Q{f.id}: {f.question}</button><span>{reviews[f.id].owner||'Unassigned'} · {reviews[f.id].action||'Next action not recorded'}</span></li>)}</ul></details>}
         <EvidenceHandoff key={"handoff-"+runId} result={result} documents={documents} ticket={ticket} onTicket={setTicket} synthetic={synthetic} onDownload={fileDownload} onApply={next=>{revision.current++;setDocuments(next.documents);setExpanded(null);execute(next.documents,question,synthetic,next.ticket)}}/>
         <FollowupPlan key={"plan-"+runId} result={result} reviews={reviews} synthetic={synthetic} onDownload={fileDownload} onQuestion={goQuestion}/>
         <nav className="research-facets" aria-label="Subquestions">{result.facets.map(f=><button type="button" key={f.id} aria-pressed={selected===f.id} onClick={()=>{setSelected(f.id);setCitation(null)}}><span>Q{f.id}</span><strong>{f.question}</strong><small className={'research-status '+f.status}>{statusLabels[f.status]}</small></button>)}</nav>
         {facet&&<article className="research-detail"><div className="research-evidence-body">
           <div className="research-detail-heading"><div><h3 id="research-active-question" tabIndex={-1}>{facet.question}?</h3></div><span className={'research-status '+facet.status}>{statusLabels[facet.status]}</span></div>
           {facet.bridge.length>0&&<div className="research-bridge"><GitBranch size={17}/><div><strong>Documented connection used for retrieval</strong><p>{facet.bridge.map((e,i)=><React.Fragment key={e.passage+e.a+e.b}>{i>0?' · ':''}{e.a} ↔ {e.b} <button className="research-cite" onClick={()=>openCitation(e.passage)}>[{e.passage}]</button></React.Fragment>)}</p></div></div>}
           {facet.differences.map((diff,i)=><section className="research-conflict" key={i}><div><h4>{diff.description}</h4></div><div className="research-pair">{[diff.a,diff.b].map(id=>{const c=byId(id);return c&&<blockquote key={id}><span>{c.title}</span><p>{c.quote}</p><button className="research-cite" onClick={()=>openCitation(id)}>Inspect [{id}]</button></blockquote>})}</div></section>)}
           <div className="research-section-head"><h4>Retrieved excerpts</h4><span>{facet.citationIds.length} selected</span></div>
           {!facet.citationIds.length?<p className="research-empty-text">No direct relevant passage was found. Add a source that explicitly addresses the question and investigate again.</p>:<div className="research-excerpts">{facet.citationIds.map(id=>{const c=byId(id);return c&&<button type="button" key={id} className="research-excerpt" onClick={()=>openCitation(id)}><span><FileText size={14}/>{c.title}</span><span>{c.quote}</span><span>Inspect source [{id}] <ArrowRight size={13}/></span></button>})}</div>}
           {facet.status==='review'&&<p className="research-unresolved">Relevant text is not necessarily a direct answer. Review the original source or supply explicit evidence; TrustLens abstains from concluding an unsupported fact.</p>}
           {chosen&&<section id="research-citation" className="research-citation-inspector" tabIndex={-1}><div className="research-section-head"><h4>Original excerpt · {chosen.title}</h4><button className="research-link" onClick={()=>setCitation(null)}>Close</button></div><blockquote>{chosen.quote}</blockquote><p>Document {chosen.document} · characters [{chosen.start}, {chosen.end}) · exact text, not model-generated</p></section>}
           <details className="research-trace"><summary><span><Layers size={17}/> Retrieval trace</span><span>3 actual passes</span></summary>{facet.steps.map(step=><div className="research-trace-row" key={step.round}><span className="research-trace-num">0{step.round}</span><div><strong>{step.reason}</strong><code>{step.query}</code><small>{step.added} new excerpt{step.added===1?'':'s'} · {statusLabels[step.status]}</small></div></div>)}<p>{result.stopReason}</p>{result.stats.excludedRisk>0&&<p>{result.stats.excludedRisk} instruction-like passages excluded from retrieval. This heuristic is not a complete security classifier.</p>}</details>
         </div>           <section className="research-human-review" aria-labelledby="research-human-review-title"><h4 id="research-human-review-title">Human follow-up</h4><p>Record the decision owner and the evidence still needed. This does not change the retrieval status.</p><div className="research-review-grid"><label>Disposition<select value={review.disposition} onChange={e=>updateReview('disposition',e.target.value)}>{REVIEW_OPTIONS.map(option=><option key={option.id} value={option.id}>{option.label}</option>)}</select></label><label>Owner or team<input value={review.owner} maxLength={100} onChange={e=>updateReview('owner',e.target.value)} placeholder="e.g. Service owner"/></label></div><label>Next action<input value={review.action} maxLength={400} onChange={e=>updateReview('action',e.target.value)} placeholder="e.g. Request approved policy version"/></label><label>Reviewer note<textarea rows={3} value={review.note} maxLength={800} onChange={e=>updateReview('note',e.target.value)}/></label><small>Changes stay in this browser tab until you export; editing sources or rerunning clears these notes.</small></section>
         </article>}
       </section>}
     </div>
   </div>
 </section>
}
