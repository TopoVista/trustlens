import React,{useEffect,useRef,useState} from 'react';
import {CalendarDays,CheckCircle2,Download,FileCheck2,LoaderCircle,RefreshCw} from 'lucide-react';
import {evidenceRequestFetch} from '../api.js';
import {agenda,agendaViews,agendaDueLabel,localAgendaToday,requestCalendarFile,validAgendaDate} from '../utils/requestAgenda.js';
import './privateEvidenceRequests.css';
import WorkspaceMCPReview from './WorkspaceMCPReview.jsx';
import GoogleCalendarHandoff from './GoogleCalendarHandoff.jsx';

const labels={OPEN:'Awaiting response',REPLY_RECORDED:'Unverified reply recorded',CLOSED_REVIEWED:'Review closed'};
const newId=()=>globalThis.crypto.randomUUID();
const operationLabels={load:'Loading requests…',refresh:'Refreshing requests…',pin:'Checking source revision…',create:'Saving request…',inspect:'Checking request…',record_reply:'Recording reply…',close_review:'Closing review…',calendar:'Preparing calendar file…'};
function ActionButton({operation,active,label,busyLabel,icon:Icon,className='tl-secondary',disabled=false,onClick}) {
 const pending=active===operation;
 return <button type="button" className={className+' per-action'} disabled={disabled||pending} aria-busy={pending||undefined} onClick={onClick}>
  <span className="per-action-glyph" aria-hidden="true">{pending?<LoaderCircle size={15} className="per-busy-glyph"/>:Icon?<Icon size={15}/>:null}</span>
  <span className="per-action-copy"><span aria-hidden={pending||undefined} className={pending?'per-action-hidden':undefined}>{label}</span><span aria-hidden={!pending||undefined} className={!pending?'per-action-hidden':undefined}>{busyLabel}</span></span>
 </button>;
}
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
 const [listing,setListing]=useState(null),[sourceId,setSourceId]=useState(''),[revision,setRevision]=useState(null),[question,setQuestion]=useState(''),[ownerLabel,setOwnerLabel]=useState(''),[due,setDue]=useState(''),[selected,setSelected]=useState(null),[summary,setSummary]=useState(''),[operation,setOperation]=useState('load'),[error,setError]=useState(''),[success,setSuccess]=useState('');
 const busy=operation!==null;
 const [view,setView]=useState('open'),[calendarReview,setCalendarReview]=useState(null);
 const controller=useRef(null),pending=useRef(null),running=useRef(false);
 const today=localAgendaToday(),buckets=agenda(listing?.requests||[],today);
 const eligible=selected?.freshness==='current'&&['OPEN','REPLY_RECORDED'].includes(selected.state)&&validAgendaDate(selected.due_date);
 const ready=documents.filter(d=>d.ingestion_status==='READY');
 const request=(suffix='',body=null,signal=controller.current?.signal)=>evidenceRequestFetch(workspace.id,ownerKey,suffix,body,signal);
 const reload=async(signal)=>setListing(await request('',null,signal));
 useEffect(()=>{
   const c=new AbortController();controller.current=c;running.current=true;setOperation('load');setSuccess('');
   request('',null,c.signal).then(data=>{if(!c.signal.aborted){setListing(data);setError('')}}).catch(e=>{if(!c.signal.aborted)setError(e.message)}).finally(()=>{if(!c.signal.aborted){running.current=false;setOperation(null)}});
   return ()=>c.abort();
 },[workspace.id,ownerKey]);
 const run=async (name,fn)=>{
   const c=controller.current;if(!c||c.signal.aborted||running.current)return;
   running.current=true;setOperation(name);setError('');setSuccess('');
   try{await fn(c.signal)}catch(e){if(!c.signal.aborted)setError(e.message)}finally{if(!c.signal.aborted){running.current=false;setOperation(null)}}
 };
 const refresh=()=>run('refresh',async signal=>{setCalendarReview(null);await reload(signal);if(selected){setSelected(await request('/'+encodeURIComponent(selected.id),null,signal))}if(!signal.aborted)setSuccess('Agenda refreshed.');});
 const selectSource=id=>{setSourceId(id);setRevision(null);pending.current=null;};
 const pin=()=>run('pin',async signal=>{
   const result=await request('/sources/'+encodeURIComponent(sourceId)+'/revision',null,signal);
   if(signal.aborted)return;setRevision(result.revision);pending.current=null;setSuccess('Source revision checked.');
 });
 const make=()=>run('create',async signal=>{
   if(!revision)throw Error('Check the current source revision first.');
   const fields={source_id:sourceId,expected_revision:revision,question:question.trim(),owner_label:ownerLabel.trim(),due_date:due||null};
   const key=JSON.stringify(fields);
   if(pending.current?.key!==key)pending.current={key,payload:{id:newId(),...fields}};
   const created=await request('',pending.current.payload,signal);
   if(signal.aborted)return;pending.current=null;setSuccess('Evidence request saved.'); setView('open');setCalendarReview(null);setQuestion('');setRevision(null);setOwnerLabel('');setDue('');
   await reload(signal);setSelected(await request('/'+encodeURIComponent(created.id),null,signal));setSummary('');
 });
 const inspect=record=>run('inspect:'+record.id,async signal=>{setCalendarReview(null);setSummary('');pending.current=null;setSelected(await request('/'+encodeURIComponent(record.id),null,signal))});
 const transition=action=>run(action,async signal=>{
   setCalendarReview(null);
   const fields={expected_version:selected.row_version,action,reply_summary:action==='record_reply'?summary.trim():''};
   const key=JSON.stringify([selected.id,fields]);
   if(pending.current?.key!==key)pending.current={key,payload:{operation_id:newId(),...fields}};
   await request('/'+encodeURIComponent(selected.id)+'/transitions',pending.current.payload,signal);
   if(signal.aborted)return;pending.current=null;setSuccess(action==='close_review'?'Review record closed.':'Unverified reply recorded for review.');setSummary('');setView(action==='close_review'?'closed':'review');
   await reload(signal);setSelected(await request('/'+encodeURIComponent(selected.id),null,signal));
 });
 const downloadCalendar=()=>run('calendar',async signal=>{
   if(!calendarReview||calendarReview!==selected)throw Error('Review the selected request before exporting.');
   const current=await request('/'+encodeURIComponent(selected.id),null,signal);
   if(signal.aborted)return;
   setCalendarReview(null);setSelected(current);
   const contents=requestCalendarFile(calendarReview,current);
   saveFile(contents,'trustlens-evidence-followup.ics','text/calendar;charset=utf-8');setSuccess('Calendar file prepared for your import.');
 });
 return <section className="private-evidence-requests" aria-label="Private evidence requests">
   <header className="per-header"><div><span className="per-eyebrow"><FileCheck2 size={15}/> Evidence follow-up</span><h2>Requests</h2><p>Keep a review queue linked to an exact source revision.</p></div><ActionButton operation="refresh" active={operation} disabled={busy} onClick={refresh} icon={RefreshCw} label="Refresh" busyLabel="Refreshing…"/></header>
   {listing&&<p role="status" className={'per-storage '+(listing.durable?'':'per-temp')}>{listing.durable?'Managed database: requests saved across service restarts.':'Temporary server storage: requests may be lost on a redeploy. Export important information separately.'} Owner-only workspace; names are labels, not invitations.</p>}
   {error&&<p role="alert" className="per-error">{error}</p>}
   <div className="per-operation-status" role="status" aria-live="polite" aria-atomic="true">{operation?<>{(operation==='load'||operation.startsWith('inspect:'))&&<LoaderCircle size={15} aria-hidden="true" className="per-busy-glyph"/>}<span>{operation.startsWith('inspect:')?operationLabels.inspect:operationLabels[operation]}</span></>:success?<><CheckCircle2 size={15} aria-hidden="true"/><span>{success}</span></>:null}</div>
   <div className={'per-layout'+(listing?.requests.length?' per-has-requests':'')} aria-busy={busy||undefined}><div className="per-main">
    <h3>Follow-up agenda</h3>
    {listing&&<><div className="per-agenda-controls" role="group" aria-label="Filter requests">{agendaViews.map(v=><button type="button" key={v.id} disabled={busy} aria-pressed={view===v.id} onClick={()=>{setView(v.id);setSelected(null);setCalendarReview(null);setSummary('')}}>{v.label}<span>{buckets[v.id].length}</span></button>)}</div><p className="per-muted">By due date · Next 7 days includes today. Counts cover loaded records only; source status checked when opened.</p></>}
    {listing?.requests.length===0&&<p className="per-muted">No requests yet. Choose an existing source to create one.</p>}
    {listing&&listing.requests.length>0&&buckets[view].length===0&&<p role="status" className="per-muted">No requests in this view.</p>}
    {listing&&buckets[view].map(r=><button key={r.id} className={'per-row '+(selected?.id===r.id?'per-selected':'')} disabled={busy} aria-busy={operation==='inspect:'+r.id||undefined} onClick={()=>inspect(r)}><span><strong>{r.question}</strong><small>{r.owner_label||'Unassigned'} · {agendaDueLabel(r,today)}</small></span><span className="per-state">{operation==='inspect:'+r.id?'Checking…':labels[r.state]||'Unknown'}</span></button>)}
    {listing&&listing.requests.length===listing.limit&&<p className="per-muted">Showing latest {listing.limit} records.</p>}
    {selected&&<article className="per-detail"><div className="per-detail-heading"><h3>{selected.question}</h3><button className="tl-secondary" onClick={()=>downloadRecord(selected)}><Download size={14}/> Export record</button></div><p>{labels[selected.state]} · revision {selected.source_revision.slice(0,12)}…</p><p className={selected.freshness==='current'?'per-muted':'per-error'}>Source check: {selected.freshness.replaceAll('_',' ')}.</p>{selected.reply_summary&&<blockquote>{selected.reply_summary}</blockquote>}
      {selected.freshness==='current'&&selected.state==='OPEN'&&<><label>Unverified reply summary<textarea rows={4} maxLength={1000} value={summary} onChange={e=>setSummary(e.target.value)} disabled={busy} placeholder="Summarize the source response; do not paste credentials or unrelated personal details."/></label><ActionButton operation="record_reply" active={operation} className="tl-primary" disabled={busy||summary.trim().length<10} onClick={()=>transition('record_reply')} icon={FileCheck2} label="Record for review" busyLabel="Recording…"/></>}
      {selected.freshness==='current'&&selected.state==='REPLY_RECORDED'&&<ActionButton operation="close_review" active={operation} disabled={busy} onClick={()=>transition('close_review')} icon={FileCheck2} label="Close review record" busyLabel="Closing…"/>}
      <GoogleCalendarHandoff key={ownerKey+':'+workspace.id+':'+selected.id+':'+selected.row_version} workspaceId={workspace.id} ownerKey={ownerKey} ticket={selected} eligible={eligible}/>
      <WorkspaceMCPReview key={'mcp:'+ownerKey+':'+workspace.id+':'+selected.id+':'+selected.row_version} workspaceId={workspace.id} ownerKey={ownerKey} ticket={selected}/>
      {eligible&&<div className="per-calendar"><button type="button" className="tl-secondary" disabled={busy} onClick={()=>setCalendarReview(selected)}><CalendarDays size={14}/> Prepare calendar file</button>
        {calendarReview===selected&&<div className="per-calendar-confirm"><p><strong>Tentative all-day follow-up: {selected.due_date}.</strong></p><p>Only a generic reminder title, request ID and date are exported. No question, source text, reply or owner label. Import it yourself; no calendar is updated here.</p><ActionButton operation="calendar" active={operation} className="tl-primary" disabled={busy} onClick={downloadCalendar} icon={CalendarDays} label="Confirm &amp; download .ics" busyLabel="Preparing file…"/><button type="button" className="tl-secondary" disabled={busy} onClick={()=>setCalendarReview(null)}>Cancel</button></div>}</div>}
      <p className="per-muted">Recording or closing a request does not approve the evidence, change source documents, or send messages.</p>
    </article>}
   </div><aside className="per-create"><h3>New request</h3><label>Source document<select disabled={busy} value={sourceId} onChange={e=>selectSource(e.target.value)}><option value="">Choose a ready source</option>{ready.map(d=><option key={d.id} value={d.id}>{d.title}</option>)}</select></label><ActionButton operation="pin" active={operation} disabled={busy||!sourceId} onClick={pin} icon={FileCheck2} label="Check source revision" busyLabel="Checking revision…"/>{revision&&<p className="per-muted">Pinned {revision.slice(0,12)}…</p>}
      <label>What needs clarification?<textarea rows={3} value={question} maxLength={500} onChange={e=>setQuestion(e.target.value)} disabled={busy}/></label>
      <label>Responsible team (label only)<input value={ownerLabel} maxLength={100} onChange={e=>setOwnerLabel(e.target.value)} disabled={busy}/></label>
      <label>Due date<input type="date" value={due} onChange={e=>setDue(e.target.value)} disabled={busy}/></label>
      <ActionButton operation="create" active={operation} className="tl-primary" disabled={busy||!revision||question.trim().length<5} onClick={make} icon={FileCheck2} label="Save evidence request" busyLabel="Saving request…"/>
    </aside></div>
 </section>;
}
