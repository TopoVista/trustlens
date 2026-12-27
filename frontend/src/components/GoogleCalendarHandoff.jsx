import React,{useEffect,useRef,useState} from 'react';
import {CalendarDays} from 'lucide-react';
import {googleCalendarFetch} from '../api.js';
import {consentUrl,matchingCallback,reviewedConfirmation,storageKey} from '../utils/googleCalendar.js';

export default function GoogleCalendarHandoff({workspaceId,ownerKey,ticket,eligible=true}){
 const [status,setStatus]=useState(null),[preview,setPreview]=useState(null),[receipt,setReceipt]=useState(null),[busy,setBusy]=useState(false),[connecting,setConnecting]=useState(false),[error,setError]=useState('');
 const life=useRef(null),active=useRef(null),popup=useRef(null),timer=useRef(null),lock=useRef(false);
 const key=storageKey(ownerKey,workspaceId);
 const cleanupPopup=()=>{clearTimeout(timer.current);timer.current=null;active.current=null;try{sessionStorage.removeItem(key)}catch{};try{popup.current?.close()}catch{};popup.current=null;};
 const req=(suffix='',body=null)=>googleCalendarFetch(workspaceId,ownerKey,suffix,body,life.current?.signal);
 const still=()=>life.current&&!life.current.signal.aborted;
 const run=async(fn)=>{if(!still()||lock.current)return;lock.current=true;setBusy(true);setError('');try{await fn()}catch(e){if(still())setError(e.message)}finally{lock.current=false;if(still())setBusy(false)}};
 useEffect(()=>{
   const controller=new AbortController();life.current=controller;lock.current=false;
   const listener=event=>{
     if(controller.signal.aborted)return;
     let pending;try{pending=JSON.parse(sessionStorage.getItem(key))}catch{return;}
     if(!pending||pending.owner!==ownerKey||pending.workspace!==workspaceId||pending.state!==active.current?.state)return;
     const verified=matchingCallback(event,window.location.origin,popup.current,pending);
     if(!verified)return;
     cleanupPopup();setConnecting(false);
     if(verified.error){setError('Google Calendar consent was not completed.');setBusy(false);return;}
     setBusy(true);lock.current=true;
     googleCalendarFetch(workspaceId,ownerKey,'/complete',verified,controller.signal).then(result=>{if(!controller.signal.aborted)setStatus({...result,configured:true})}).catch(()=>{if(!controller.signal.aborted)setError('Calendar authorization failed. Reconnect or use the calendar file.')}).finally(()=>{lock.current=false;if(!controller.signal.aborted)setBusy(false)});
   };
   window.addEventListener('message',listener);
   googleCalendarFetch(workspaceId,ownerKey,'',null,controller.signal).then(r=>{if(!controller.signal.aborted)setStatus(r)}).catch(()=>{if(!controller.signal.aborted)setError('Calendar connection unavailable. The calendar file is still available.')});
   googleCalendarFetch(workspaceId,ownerKey,'/receipts/'+ticket.id,null,controller.signal).then(r=>{if(!controller.signal.aborted)setReceipt(r.receipt)}).catch(()=>{});
   return ()=>{controller.abort();cleanupPopup();window.removeEventListener('message',listener)};
 },[workspaceId,ownerKey,ticket.id,ticket.row_version]);
 const connect=()=>{
   if(!still()||lock.current||active.current)return;
   const w=window.open('about:blank','_blank','popup,width=560,height=680');
   if(!w){setError('Allow the confirmation window or use the calendar file.');return;}
   popup.current=w;lock.current=true;setBusy(true);setConnecting(true);setError('');
   req('/authorize',{}).then(result=>{
     if(!still()||popup.current!==w)return;
     const checked=consentUrl(result.authorization_url,window.location.origin);
     const pending={state:checked.state,owner:ownerKey,workspace:workspaceId,expires:Date.now()+300000};
     sessionStorage.setItem(key,JSON.stringify(pending));active.current=pending;
     timer.current=setTimeout(()=>{cleanupPopup();lock.current=false;if(still()){setBusy(false);setConnecting(false);setError('Calendar authorization expired. Connect again.')}},300000);
     w.location.replace(checked.url);
   }).catch(()=>{if(popup.current!==w)return;cleanupPopup();lock.current=false;if(still()){setBusy(false);setConnecting(false);setError('Could not start Calendar authorization. Use the calendar file instead.')}});
 };
 const cancel=()=>{cleanupPopup();lock.current=false;setBusy(false);setConnecting(false);setError('Calendar connection cancelled.');};
 const disconnect=()=>run(async()=>{setPreview(null);try{setStatus({...await req('/disconnect',{}),configured:true})}catch(e){setStatus(s=>({...s,connected:false}));throw Error('Disconnected locally. Google revocation could not be verified.')}});
 const prepare=()=>run(async()=>{setPreview(await req('/preview',{ticket_id:ticket.id,expected_version:ticket.row_version}));});
 const confirm=()=>run(async()=>{const body=reviewedConfirmation(preview,ticket);setPreview(null);try{setReceipt(await req('/confirm',body))}catch(e){if(e.status===409||e.status===404||e.status===422)throw e;setReceipt({status:'PENDING_UNKNOWN'});throw Error('Calendar outcome is uncertain. Refresh receipts before trying again.')}});
 return <section className="per-google-calendar" aria-label="Google Calendar connection"><div className="per-google-heading"><CalendarDays size={16}/><strong>Google Calendar</strong><span>{status?.connected?'Connected for this session':status?.configured?'Disconnected':status?'Not configured':'Checking…'}</span></div>
  {error&&<p className="per-error" role="alert">{error}</p>}
  {status?.configured&&!status.connected&&<>{connecting?<button type="button" className="tl-secondary" onClick={cancel}>Cancel connection</button>:<button type="button" className="tl-secondary" disabled={busy} onClick={connect}>Connect Google Calendar</button>}<p className="per-muted">Only calendars created by TrustLens. No inbox, existing calendar access or invitations.</p></>}
  {status?.connected&&<><button type="button" className="tl-secondary" disabled={busy} onClick={disconnect}>Disconnect</button>{eligible&&!receipt&&!preview&&<button type="button" className="tl-secondary" disabled={busy} onClick={prepare}>Review Calendar entry</button>}</>}
  {preview&&<div className="per-calendar-confirm"><p><strong>{preview.event.summary}</strong></p><p>All day • {preview.event.start.date} • private, tentative, no notification alarms • TrustLens-created calendar.</p><p>Only this generic title and date are sent; no evidence text or invitees.</p><button type="button" className="tl-primary" disabled={busy} onClick={confirm}>Confirm &amp; add entry</button><button type="button" className="tl-secondary" disabled={busy} onClick={()=>setPreview(null)}>Cancel</button></div>}
  {receipt&&<p role="status" className={receipt.status==='CONFIRMED'?'per-muted':'per-error'}>{receipt.status==='CONFIRMED'?'Entry confirmed by Google.':'Delivery uncertain; check your TrustLens-created calendar. Do not retry automatically.'}</p>}
  {!status?.configured&&<p className="per-muted">Use the existing calendar file below. No external calendar is connected.</p>}
 </section>;
}
