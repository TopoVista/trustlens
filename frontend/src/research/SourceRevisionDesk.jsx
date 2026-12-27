import React,{useEffect,useRef,useState} from 'react';
import {ArrowLeft,ArrowRight,GitCompare,Download,AlertTriangle} from 'lucide-react';
import {compareRevision,revisionPacket} from './sourceRevision.js';
import {LIMIT} from './engine.js';
const names={reported:'Direct report',competing:'Competing reports',review:'Needs more evidence',unresolved:'No direct evidence'};
function Excerpts({items,label}){
 return <section className="revision-passage-column"><h4>{label}</h4>{items.length?items.map(c=><blockquote key={c.id}><span>{c.title} · [{c.id}] · characters [{c.start}, {c.end})</span><p>{c.quote}</p></blockquote>):<p>No selected excerpts.</p>}</section>;
}
export default function SourceRevisionDesk({baseline,preset,onBack,onApply,onDownload}){
 const [source,setSource]=useState(preset?.sourceId||1),[old,setOld]=useState(preset?.oldLabel||''),[next,setNext]=useState(preset?.newLabel||''),[replacement,setReplacement]=useState(preset?.replacement||'');
 const [comparison,setComparison]=useState(null),[selected,setSelected]=useState(1),[error,setError]=useState(''),[busy,setBusy]=useState(false);
 const revision=useRef(0),heading=useRef(null);
 useEffect(()=>()=>{revision.current++},[]);
 function clear(){revision.current++;setComparison(null);setError('');setBusy(false)}
 function selectSource(value){clear();setSource(Number(value));setReplacement('');setOld('');setNext('')}
 async function compare(){
  const request=++revision.current;setBusy(true);setError('');setComparison(null);
  try{const data=await compareRevision(baseline,source,old,next,replacement);if(request!==revision.current)return;setComparison(data);setSelected(data.findings.find(f=>f.impacted)?.questionId||data.findings[0]?.questionId);requestAnimationFrame(()=>heading.current?.focus({preventScroll:false}))}
  catch(e){if(request===revision.current)setError(e.message)}
  finally{if(request===revision.current)setBusy(false)}
 }
 const focus=comparison?.findings.find(x=>x.questionId===selected);
 return <section className="revision-desk" aria-labelledby="revision-title">
 <header className="research-titlebar"><div><button type="button" className="research-link" onClick={onBack}><ArrowLeft size={14}/> Evidence workbench</button><h1 id="revision-title">Source revision review</h1><p>Re-run the same questions when one policy or technical source changes. Find what has to be reviewed again.</p></div><span className="research-mode">{baseline.synthetic?'Synthetic service policy case':'Captured local dossier'}</span></header>
 <div className="revision-workspace">
 <aside className="revision-intake">
 <h2>Replace one source</h2><p>{baseline.documents.length} captured sources · {baseline.result.facets.length} fixed questions. Original corpus and reviewer notes stay unchanged.</p>
 <label>Document<select aria-label="Document to replace" value={source} onChange={e=>selectSource(e.target.value)} disabled={busy}>{baseline.documents.map((d,i)=><option value={i+1} key={i}>D{i+1} · {d.title}</option>)}</select></label>
 <label>Baseline version label<input value={old} maxLength={100} onChange={e=>{clear();setOld(e.target.value)}} placeholder="e.g. Approved v1" disabled={busy}/></label>
 <label>New version label<input value={next} maxLength={100} onChange={e=>{clear();setNext(e.target.value)}} placeholder="e.g. Working v2" disabled={busy}/></label>
 <details><summary>View captured source text</summary><pre>{baseline.documents[source-1].text}</pre></details>
 <label>Replacement source text<textarea value={replacement} rows={8} maxLength={LIMIT.source} onChange={e=>{clear();setReplacement(e.target.value)}} disabled={busy}/></label><small>{replacement.length.toLocaleString()} / 40,000 characters</small>
 <button type="button" className="research-primary" disabled={busy||!old.trim()||!next.trim()||!replacement.trim()} onClick={compare}><GitCompare size={15}/> {busy?'Comparing…':'Compare revisions'}</button>
 <p className="research-small">No external upload. Labels are user-supplied; text hashes identify versions, not authenticity.</p>
 {error&&<p role="alert" className="research-error">{error}</p>}
 </aside>
 <div className="revision-result">
 {!comparison?<section className="research-empty"><h2>Which evidence will change?</h2><p>Supply the new policy version to see which questions have different cited passages or retrieval outcomes. Missing evidence remains visible.</p><ol>{baseline.result.facets.map(f=><li key={f.id}>Q{f.id} · {f.question}</li>)}</ol></section>:<>
 <section className="revision-overview"><div className="research-panel-head"><div><h2 tabIndex={-1} ref={heading}>Review impact</h2><p>{comparison.title}</p></div><button type="button" className="research-secondary" onClick={()=>onDownload(revisionPacket(comparison),'trustlens-source-revision.json')}><Download size={15}/> Export comparison</button></div>
 <div className="revision-versions"><div><strong>{comparison.oldVersion}</strong><code title={comparison.oldHash}>{comparison.oldHash.slice(0,12)}…</code></div><ArrowRight size={17}/><div><strong>{comparison.newVersion}</strong><code title={comparison.newHash}>{comparison.newHash.slice(0,12)}…</code></div></div>
 <p role="status"><strong>{comparison.findings.filter(f=>f.impacted).length} of {comparison.findings.length} questions need renewed review</strong> · {comparison.findings.filter(f=>f.stillUnresolved).length} still have competing or incomplete evidence.</p>{comparison.identicalContent&&<p>Identical source text. No version-content difference detected.</p>}
 <p className="research-small">No detected change means selected excerpts and retrieval status were unchanged, not that nothing elsewhere is affected. Candidate text is not verified or approved.</p>
 <div className="revision-action"><button className="research-primary" type="button" onClick={()=>onApply(comparison)} disabled={comparison.identicalContent}>Use candidate in workbench <ArrowRight size={15}/></button><span><AlertTriangle size={15}/> Previous reviews and plans will clear before the candidate is opened.</span></div></section>
 <nav className="revision-queue" aria-label="Question impact">{comparison.findings.map(f=><button type="button" aria-pressed={f.questionId===selected} key={f.questionId} onClick={()=>setSelected(f.questionId)}><span>Q{f.questionId}</span><strong>{f.question}</strong><small>{f.impacted?'Review again':f.stillUnresolved?'Still unresolved':'No retrieved change'}</small></button>)}</nav>
 {focus&&<section className="revision-focus"><h3>{focus.question}?</h3><p>{names[focus.beforeStatus]} → {names[focus.afterStatus]}</p>{focus.reasons.length>0?<ul>{focus.reasons.map(x=><li key={x}>{x}</li>)}</ul>:<p>No selected citation or retrieval status difference.</p>}<p className="research-small">Previous human review: {focus.priorReview}. Not transferred to the new version.</p>
 <div className="revision-compare"><Excerpts label="Before · retrieved evidence" items={focus.before}/><Excerpts label="After · retrieved evidence" items={focus.after}/></div><details><summary>Exact added and removed citation spans ({focus.added.length+focus.removed.length})</summary><div className="revision-compare"><Excerpts label="Removed" items={focus.removed}/><Excerpts label="Added" items={focus.added}/></div></details></section>}
 </>}
 </div></div>
 </section>
}
