import React,{useEffect,useRef,useState} from 'react';
import {Mail,CalendarDays,ShieldCheck} from 'lucide-react';
import {workspaceMCPFetch} from '../api.js';
import {checkedFixtureConsent,matchingFixtureCallback,reviewForm,receiptMessage,statusLabel,canUseFixture} from '../utils/workspaceMCPReview.js';
import './workspaceMCPReview.css';

export default function WorkspaceMCPReview({workspaceId,ownerKey,ticket,fixtureDriver=null,request=workspaceMCPFetch}){
 const [service,setService]=useState('gmail'),[status,setStatus]=useState(null),[receipt,setReceipt]=useState(null);
 const [busy,setBusy]=useState(false),[error,setError]=useState(''),[link,setLink]=useState(null),[preview,setPreview]=useState(null),[form,setForm]=useState(null);
 const [start,setStart]=useState(''),[end,setEnd]=useState(''),[zone,setZone]=useState('');
 const life=useRef(null),pending=useRef(null),popup=useRef(null),timer=useRef(null),lock=useRef(false);
 const context={owner:ownerKey,workspace:workspaceId,service};
 const req=(suffix='',body=null,signal=life.current?.signal)=>request(workspaceId,ownerKey,service,suffix,body,signal);
 const still=(controller)=>controller===life.current&&!controller.signal.aborted;
 const resetPopup=()=>{clearTimeout(timer.current);timer.current=null;pending.current=null;try{popup.current?.close()}catch{}popup.current=null;};
 const run=async(fn)=>{const ctl=life.current;if(!ctl||!still(ctl)||lock.current)return;lock.current=true;setBusy(true);setError('');try{await fn(ctl)}catch(e){if(still(ctl))setError(e.message||'Review unavailable.')}finally{if(still(ctl)){lock.current=false;setBusy(false)}}};
 const refresh=async(ctl)=>{const [s,r]=await Promise.all([req('',null,ctl.signal),req('/receipts/'+ticket.id,null,ctl.signal)]);if(still(ctl)){setStatus(s);setReceipt(r.receipt)}};
 useEffect(()=>{
  const ctl=new AbortController();life.current=ctl;lock.current=false;setBusy(false);setStatus(null);setReceipt(null);setLink(null);setPreview(null);setForm(null);setError('');
  refresh(ctl).catch(()=>{if(still(ctl)){setStatus({mode:'disabled',live_connected:false});setError('Workspace review is unavailable. Existing evidence and calendar-file workflows remain available.')}});
  const listener=event=>{
   const matched=matchingFixtureCallback(event,window.location.origin,popup.current,pending.current,context);
   if(!matched||!still(ctl))return;
   resetPopup();lock.current=false;setBusy(false);
   if(matched.error){setError('Fixture consent cancelled. No account connected.');refresh(ctl).catch(()=>{});return;}
   run(async c=>{const result=await req('/complete',matched,c.signal);if(still(c)){if(result.synthetic!==true||result.linked!==false||typeof result.verified_email!=='string'||!result.link_review_id)throw Error('Unsupported account review.');setLink(result);setStatus(s=>({...s,phase:'review'}))}});
  };
  window.addEventListener('message',listener);
  return()=>{ctl.abort();resetPopup();window.removeEventListener('message',listener)};
 },[workspaceId,ownerKey,ticket.id,ticket.row_version,service]);
 const active=canUseFixture(status,fixtureDriver);
 const connect=()=>run(async ctl=>{
  if(!active)throw Error('Workspace MCP is not enabled.');
  const w=fixtureDriver.open();
  if(!w)throw Error('Fixture popup unavailable.');
  popup.current=w;
  try{const result=await req('/authorize',{opt_in:true},ctl.signal);
  if(!still(ctl)||popup.current!==w)return;
  if(result.synthetic!==true)throw Error('Only synthetic consent is accepted.');
  const checked=checkedFixtureConsent(result.authorization_url,window.location.origin,service);
  pending.current={...context,state:checked.state,expires:Date.now()+300000};
  setStatus(s=>({...s,phase:'pending'}));
  timer.current=setTimeout(()=>{resetPopup();if(still(ctl)){setStatus(s=>({...s,phase:'disconnected'}));setError('Fixture review timed out. Disconnect locally before reconnecting.')}},300000);
  // Fixture driver only: production never opens Google or navigates to this URL.
  fixtureDriver.showConsent(w,checked.url);
  }catch(e){resetPopup();throw e;}
 });
 const disconnect=()=>run(async ctl=>{if(!active)throw Error('Workspace MCP is not enabled.');resetPopup();setLink(null);setPreview(null);setForm(null);
  await req('/disconnect',{},ctl.signal);await refresh(ctl);
 });
 const linkAccount=()=>run(async ctl=>{if(!active||!link)return;await req('/link',{review_id:link.link_review_id,confirmed:true},ctl.signal);if(still(ctl)){setLink(null);await refresh(ctl)}});
 const prepare=()=>run(async ctl=>{if(!active||receipt||ticket.freshness!=='current'||ticket.state!=='OPEN')return;
  const args={ticket_id:ticket.id,version:ticket.row_version,opt_in:true,...(service==='calendar'?{start:start+':00',end:end+':00',zone}:{})};
  const p=await req('/preview',args,ctl.signal);if(still(ctl)){if(p.synthetic!==true||!p.action||!p.review_digest)throw Error('Unsupported action preview.');setPreview(p)}
 });
 const applyResult=async(result,ctl)=>{if(!still(ctl))return;setPreview(null);if(result.state==='awaiting_human'){try{setForm(reviewForm(result))}catch(e){setForm(null);setError(e.message)}}else setForm(null);await refresh(ctl)};
 const confirm=()=>run(async ctl=>{if(!active||!preview)return;const digest=preview.review_digest;setPreview(null);
  try{await applyResult(await req('/confirm',{ticket_id:ticket.id,version:ticket.row_version,review_digest:digest,confirmed:true},ctl.signal),ctl)}
  catch(e){if(still(ctl)){setError('Outcome unavailable. Refresh the receipt; do not repeat.');setReceipt({status:'uncertain'})}}
 });
 const respond=choice=>run(async ctl=>{if(!active||!form)return;const digest=form.digest;setForm(null);
  try{await applyResult(await req('/respond',{ticket_id:ticket.id,version:ticket.row_version,form_digest:digest,choice},ctl.signal),ctl)}
  catch(e){if(still(ctl)){setError('Outcome unavailable. Refresh the receipt; do not repeat.');setReceipt({status:'uncertain'})}}
 });
 return <section className="wmcp" aria-label="Workspace automation review">
  <header className="wmcp-heading"><ShieldCheck size={17} aria-hidden="true"/><div><h4>Workspace automation</h4><span className="wmcp-status" role="status">{statusLabel(status)}</span></div></header>
  <div className="wmcp-tabs" aria-label="Review service">{[['gmail','Gmail',Mail],['calendar','Calendar',CalendarDays]].map(([id,label,Icon])=><button key={id} type="button" className="tl-secondary" aria-pressed={service===id} disabled={busy} onClick={()=>setService(id)}><Icon size={14} aria-hidden="true"/>{label}</button>)}</div>
  {!active&&<p className="wmcp-note">No live connection, email or event is available here. Continue reviewing evidence or use the existing calendar-file option. Google access requires separate verified consent.</p>}
  {active&&<><p className="wmcp-note">Synthetic review only. No real email or calendar event is sent.</p>
  {status.phase==='disconnected'&&!link&&<button className="tl-secondary" type="button" disabled={busy} onClick={connect}>Start fixture consent</button>}
  {(status.phase!=='disconnected'||link)&&<button className="tl-secondary" type="button" disabled={busy} onClick={disconnect}>Disconnect fixture</button>}
  {link&&<div className="wmcp-review"><h5>Review linked identity</h5><p>{link.verified_email}</p><button className="tl-primary" type="button" disabled={busy} onClick={linkAccount}>Confirm fixture account</button></div>}
  {status.phase==='linked'&&!receipt&&!preview&&!form&&<>{service==='calendar'&&<div className="wmcp-times"><label>Start<input type="datetime-local" value={start} onChange={e=>setStart(e.target.value)}/></label><label>End<input type="datetime-local" value={end} onChange={e=>setEnd(e.target.value)}/></label><label>Time zone (IANA)<input value={zone} onChange={e=>setZone(e.target.value)} placeholder="Asia/Kolkata"/></label></div>}
  <button type="button" className="tl-secondary" disabled={busy||ticket.freshness!=='current'||ticket.state!=='OPEN'||(service==='calendar'&&(!start||!end||!zone))} onClick={prepare}>Preview private action</button></>}
  {preview&&<div className="wmcp-review"><h5>Review exact action</h5><dl>{Object.entries(preview.action).map(([k,v])=><React.Fragment key={k}><dt>{k}</dt><dd>{typeof v==='object'?JSON.stringify(v):String(v)}</dd></React.Fragment>)}</dl><button className="tl-primary" type="button" disabled={busy} onClick={confirm}>Confirm once (fixture)</button><button className="tl-secondary" type="button" onClick={()=>setPreview(null)}>Cancel preview</button></div>}
  {form&&<div className="wmcp-review"><h5>Provider review</h5><p className="wmcp-provider-text">{form.message}</p><p>{form.question}</p><div className="wmcp-actions">{form.choices.map(c=><button key={c.value} className={c.value==='ALLOW_ONCE'?'tl-primary':'tl-secondary'} type="button" disabled={busy} onClick={()=>respond(c.value)}>{c.label}</button>)}<button className="tl-secondary" type="button" disabled={busy} onClick={()=>respond('cancel')}>Cancel</button></div></div>}</>}
  {receipt&&<p role="status" className="wmcp-note">{receiptMessage(receipt)}</p>}
  {error&&<p role="alert" className="per-error">{error}</p>}
 </section>;
}
