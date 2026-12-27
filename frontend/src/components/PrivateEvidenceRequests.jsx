import React,{useEffect,useRef,useState} from 'react';
import {CalendarDays,Download,FileCheck2,RefreshCw} from 'lucide-react';
import {evidenceRequestFetch} from '../api.js';
import {agenda,agendaViews,agendaDueLabel,localAgendaToday,requestCalendarFile,validAgendaDate} from '../utils/requestAgenda.js';
import './privateEvidenceRequests.css';
import GoogleCalendarHandoff from './GoogleCalendarHandoff.jsx';

const labels={OPEN:'Awaiting response',REPLY_RECORDED:'Unverified reply recorded',CLOSED_REVIEWED:'Review closed'};
const newId=()=>globalThis.crypto.randomUUID();
function saveFile(contents,filename,type) {
 const blob=new Blob([contents],{type});
 const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download=filename;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function downloadRecord(record) {
 const fields=['id','workspace_id','source_id','source_revision','question','owner_label','due_date','state','reply_summary','row_version','created_at','updated_at','freshness'];
 const exported=Object.fromEntries(fields.map(k=>[k,record[k]]));
 saveFile(JSON.stringify({schema:'trustlens-private-request-export-v1',record:exported,notice:'Private review metadata and unverified reply only. No source corpus; not an import or approval receipt.'},null,2),'evidence-request-'+record.id+'.json','application/json');
}

export default function PrivateEvidenceRequests({workspace,documents,ownerKey}) {
 const [listing,setListing]=useState(null),[sourceId,setSourceId]=useState(''),[revision,setRevision]=useState(null),[question,setQuestion]=useState(''),[ownerLabel,setOwnerLabel]=useState(''),[due,setDue]=useState(''),[selected,setSelected]=useState(null),[summary,setSummary]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const [view,setView]=useState('open'),[calendarReview,setCalendarReview]=useState(null);
 const controller=useRef(null),pending=useRef(null);
 const today=localAgendaToday(),buckets=agenda(listing?.requests||[],today);
 const eligible=selected?.freshness==='current'&&['OPEN','REPLY_RECORDED'].includes(selected.state)&&validAgendaDate(selected.due_date);
 const ready=documents.filter(d=>d.ingestion_status==='READY');
 const request=(suffix='',body=null,signal=controller.current?.signal)=>evidenceRequestFetch(workspace.id,ownerKey,suffix,body,signal);
 const reload=async(signal)=>setListing(await request('',null,signal));
 useEffect(()=>{
   const c=new AbortController();controller.current=c;setBusy(true);
   request('',null,c.signal).then(data=>{if(!c.signal.aborted){setListing(data);setError('')}}).catch(e=>{if(!c.signal.aborted)setError(e.message)}).finally(()=>{if(!c.signal.aborted)setBusy(false)});
   return ()=>c.abort();
 },[workspace.id,ownerKey]);
 const run=async fn=>{
   const c=controller.current;if(!c||c.signal.aborted||busy)return;
   setBusy(true);setError('');
   try{await fn(c.signal)}catch(e){if(!c.signal.aborted)setError(e.message)}finally{if(!c.signal.aborted)setBusy(false)}
 };
 const refresh=()=>run(async signal=>{setCalendarReview(null);await reload(signal);if(selected){setSelected(await request('/'+encodeURIComponent(selected.id),null,signal))}});
 const selectSource=id=>{setSourceId(id);setRevision(null);pending.current=null;};
 const pin=()=>run(async signal=>{
   const result=await request('/sources/'+encodeURIComponent(sourceId)+'/revision',null,signal);
   setRevision(result.revision);pending.current=null;
 });
 const make=()=>run(async signal=>{
   if(!revision)throw Error('Check the current source revision first.');
   const fields={source_id:sourceId,expected_revision:revision,question:question.trim(),owner_label:ownerLabel.trim(),due_date:due||null};
   const key=JSON.stringify(fields);
   if(pending.current?.key!==key)pending.current={key,payload:{id:newId(),...fields}};
   const created=await request('',pending.current.payload,signal);
   pending.current=null; setView('open');setCalendarReview(null);setQuestion('');setRevision(null);setOwnerLabel('');setDue('');
   await reload(signal);setSelected(await request('/'+encodeURIComponent(created.id),null,signal));setSummary('');
 });
 const inspect=record=>run(async signal=>{setCalendarReview(null);setSummary('');pending.current=null;setSelected(await request('/'+encodeURIComponent(record.id),null,signal))});
 const transition=action=>run(async signal=>{
   setCalendarReview(null);
   const fields={expected_version:selected.row_version,action,reply_summary:action==='record_reply'?summary.trim():''};
   const key=JSON.stringify([selected.id,fields]);
   if(pending.current?.key!==key)pending.current={key,payload:{operation_id:newId(),...fields}};
   await request('/'+encodeURIComponent(selected.id)+'/transitions',pending.current.payload,signal);
   pending.current=null;setSummary('');setView(action==='close_review'?'closed':'review');
   await reload(signal);setSelected(await request('/'+encodeURIComponent(selected.id),null,signal));
 });
 const downloadCalendar=()=>run(async signal=>{
   if(!calendarReview||calendarReview!==selected)throw Error('Review the selected request before exporting.');
   const current=await request('/'+encodeURIComponent(selected.id),null,signal);
   if(signal.aborted)return;
   setCalendarReview(null);setSelected(current);
   const contents=requestCalendarFile(calendarReview,current);
   saveFile(contents,'trustlens-evidence-followup.ics','text/calendar;charset=utf-8');
 });
 return <section className="private-evidence-requests" aria-label="Private evidence requests">
   <header className="per-header"><div><span className="per-eyebrow"><FileCheck2 size={15}/> Evidence follow-up</span><h2>Requests</h2><p>Keep a review queue linked to an exact source revision.</p></div><button className="tl-secondary" disabled={busy} onClick={refresh}><RefreshCw size={14}/> Refresh</button></header>
   {listing&&<p role="status" className={'per-storage '+(listing.durable?'':'per-temp')}>{listing.durable?'Managed database: requests saved across service restarts.':'Temporary server storage: requests may be lost on a redeploy. Export important information separately.'} Owner-only workspace; names are labels, not invitations.</p>}
   {error&&<p role="alert" className="per-error">{error}</p>}
   {!listing&&busy&&<p>Loading your private requests…</p>}
   <div className={'per-layout'+(listing?.requests.length?' per-has-requests':'')}><div className="per-main">
    <h3>Follow-up agenda</h3>
    {listing&&<><div className="per-agenda-controls" role="group" aria-label="Filter requests">{agendaViews.map(v=><button type="button" key={v.id} disabled={busy} aria-pressed={view===v.id} onClick={()=>{setView(v.id);setSelected(null);setCalendarReview(null);setSummary('')}}>{v.label}<span>{buckets[v.id].length}</span></button>)}</div><p className="per-muted">By due date · Next 7 days includes today. Counts cover loaded records only; source status checked when opened.</p></>}
    {listing?.requests.length===0&&<p className="per-muted">No requests yet. Choose an existing source to create one.</p>}
    {listing&&listing.requests.length>0&&buckets[view].length===0&&<p role="status" className="per-muted">No requests in this view.</p>}
    {listing&&buckets[view].map(r=><button key={r.id} className={'per-row '+(selected?.id===r.id?'per-selected':'')} disabled={busy} onClick={()=>inspect(r)}><span><strong>{r.question}</strong><small>{r.owner_label||'Unassigned'} · {agendaDueLabel(r,today)}</small></span><span className="per-state">{labels[r.state]||'Unknown'}</span></button>)}
    {listing&&listing.requests.length===listing.limit&&<p className="per-muted">Showing latest {listing.limit} records.</p>}
    {selected&&<article className="per-detail"><div className="per-detail-heading"><h3>{selected.question}</h3><button className="tl-secondary" onClick={()=>downloadRecord(selected)}><Download size={14}/> Export record</button></div><p>{labels[selected.state]} · revision {selected.source_revision.slice(0,12)}…</p><p className={selected.freshness==='current'?'per-muted':'per-error'}>Source check: {selected.freshness.replaceAll('_',' ')}.</p>{selected.reply_summary&&<blockquote>{selected.reply_summary}</blockquote>}
      {selected.freshness==='current'&&selected.state==='OPEN'&&<><label>Unverified reply summary<textarea rows={4} maxLength={1000} value={summary} onChange={e=>setSummary(e.target.value)} disabled={busy} placeholder="Summarize the source response; do not paste credentials or unrelated personal details."/></label><button className="tl-primary" disabled={busy||summary.trim().length<10} onClick={()=>transition('record_reply')}>Record for review</button></>}
      {selected.freshness==='current'&&selected.state==='REPLY_RECORDED'&&<button className="tl-secondary" disabled={busy} onClick={()=>transition('close_review')}>Close review record</button>}
      <GoogleCalendarHandoff key={ownerKey+':'+workspace.id+':'+selected.id+':'+selected.row_version} workspaceId={workspace.id} ownerKey={ownerKey} ticket={selected} eligible={eligible}/>
      {eligible&&<div className="per-calendar"><button type="button" className="tl-secondary" disabled={busy} onClick={()=>setCalendarReview(selected)}><CalendarDays size={14}/> Prepare calendar file</button>
        {calendarReview===selected&&<div className="per-calendar-confirm"><p><strong>Tentative all-day follow-up: {selected.due_date}.</strong></p><p>Only a generic reminder title, request ID and date are exported. No question, source text, reply or owner label. Import it yourself; no calendar is updated here.</p><button type="button" className="tl-primary" disabled={busy} onClick={downloadCalendar}>Confirm &amp; download .ics</button><button type="button" className="tl-secondary" disabled={busy} onClick={()=>setCalendarReview(null)}>Cancel</button></div>}</div>}
      <p className="per-muted">Recording or closing a request does not approve the evidence, change source documents, or send messages.</p>
    </article>}
   </div><aside className="per-create"><h3>New request</h3><label>Source document<select disabled={busy} value={sourceId} onChange={e=>selectSource(e.target.value)}><option value="">Choose a ready source</option>{ready.map(d=><option key={d.id} value={d.id}>{d.title}</option>)}</select></label><button className="tl-secondary" disabled={busy||!sourceId} onClick={pin}>Check source revision</button>{revision&&<p className="per-muted">Pinned {revision.slice(0,12)}…</p>}
      <label>What needs clarification?<textarea rows={3} value={question} maxLength={500} onChange={e=>setQuestion(e.target.value)} disabled={busy}/></label>
      <label>Responsible team (label only)<input value={ownerLabel} maxLength={100} onChange={e=>setOwnerLabel(e.target.value)} disabled={busy}/></label>
      <label>Due date<input type="date" value={due} onChange={e=>setDue(e.target.value)} disabled={busy}/></label>
      <button className="tl-primary" disabled={busy||!revision||question.trim().length<5} onClick={make}>Save evidence request</button>
    </aside></div>
 </section>;
}
