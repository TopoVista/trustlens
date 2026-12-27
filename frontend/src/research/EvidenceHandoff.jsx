import React,{useState} from 'react';
import {Mail,ArrowRight,Download} from 'lucide-react';
import {createTicket,unresolvedFacets,updateTicket,emailDraft,stageReply,applyReply,handoffPacket} from './evidenceHandoff.js';
import {DECISION_LABELS} from './decisionMemo.js';

export default function EvidenceHandoff({result,documents,ticket,onTicket,synthetic,onApply,onDownload}){
 const [choice,setChoice]=useState(''),[reply,setReply]=useState(''),[staged,setStaged]=useState(null),[error,setError]=useState('');
 const facets=unresolvedFacets(result),facet=facets.find(f=>String(f.id)===choice)||facets[0];
 const act=fn=>{try{fn();setError('')}catch(e){setError(e.message)}};
 if(!facet&&!ticket)return null;
 return <details className="evidence-handoff" open={Boolean(ticket)||undefined}>
  <summary><Mail size={17}/> Evidence requests <small>Local review only</small></summary>
  <p>Request missing information, then evaluate a pasted response against this exact investigation. Nothing is sent to a recipient or marked approved automatically.</p>
  {!ticket&&facet&&<div className="handoff-create"><label>Question<select value={String(facet.id)} onChange={e=>setChoice(e.target.value)}>{facets.map(f=><option key={f.id} value={f.id}>Q{f.id} · {f.question}</option>)}</select></label><button className="research-secondary" onClick={()=>act(()=>onTicket(createTicket(result,documents,facet.id)))}>Create request <ArrowRight size={14}/></button></div>}
  {ticket&&<><div className="handoff-ticket"><div><strong>{ticket.state==='REVIEW_NEEDED'?'Awaiting evidence':'Reply added · human review required'}</strong><p>{ticket.question}</p><code>{ticket.id}</code></div><button className="research-secondary" onClick={()=>onDownload(handoffPacket(ticket,staged),'trustlens-evidence-request.json')}><Download size={14}/> Export request</button></div>
  {ticket.state==='REVIEW_NEEDED'&&<div className="handoff-columns"><section><label>Owner or team<input value={ticket.owner} onChange={e=>act(()=>onTicket(updateTicket(ticket,'owner',e.target.value)))} maxLength={100}/></label><label>Requested by<input type="date" value={ticket.due} onChange={e=>act(()=>onTicket(updateTicket(ticket,'due',e.target.value)))}/></label><label>Copy-ready email draft<textarea readOnly rows={8} value={emailDraft(ticket)}/></label></section>
   <section><label>Paste a reply<textarea rows={7} maxLength={40075} value={reply} onChange={e=>{setReply(e.target.value);setStaged(null)}} placeholder={'Reference: '+ticket.id+'\nPaste source text here.'}/></label><button className="research-secondary" disabled={!reply.trim()} onClick={()=>act(()=>setStaged(stageReply(ticket,reply,result,documents)))}>Preview evidence update</button>
   {staged&&<div className="handoff-preview"><strong>{DECISION_LABELS[staged.beforeStatus]} → {DECISION_LABELS[staged.afterStatus]}</strong><p>Candidate only. Source authority is not verified.</p>{staged.facets.map(f=><div key={f.id}><b>Q{f.id}: {f.before} → {f.after}</b>{f.citations.map(c=><blockquote key={c.id}>{c.quote}</blockquote>)}</div>)}<button className="research-primary" onClick={()=>act(()=>{const next=applyReply(ticket,staged,reply,result,documents);onApply(next);setStaged(null);setReply('')})}>Apply as unverified evidence</button></div>}</section></div>}
  <button className="research-link" onClick={()=>{onTicket(null);setReply('');setStaged(null);setError('')}}>{ticket.state==='REVIEW_NEEDED'?'Discard local request':'Close request record'}</button></>}
  {error&&<p className="research-error" role="alert">{error}</p>}
  <p className="research-small">{synthetic?'Synthetic source record. ':''}Requests are kept in this tab; export before closing. Applying a reply clears earlier decision reviews and follow-up drafts, not the request record.</p>
 </details>;
}
