import React,{useEffect,useRef,useState} from 'react';
import {ClipboardCheck,RefreshCw,ArrowRight,CalendarDays} from 'lucide-react';
import {decisionRegisterFetch,evidenceRequestFetch} from '../api.js';
import './decisionRegister.css';

const outcomes={PROCEED:'Proceed',HOLD:'Hold',STOP:'Stop'};
const blank=()=>({outcome:'',rationale:'',next_action:'',responsible_label:'',review_date:''});

export default function DecisionRegister({workspace,ownerKey}) {
  const [listing,setListing]=useState(null),[eligible,setEligible]=useState([]),[ticket,setTicket]=useState('');
  const [review,setReview]=useState(null),[fields,setFields]=useState(blank),[confirm,setConfirm]=useState(null),[record,setRecord]=useState(null);
  const [busy,setBusy]=useState(true),[error,setError]=useState(''),[notice,setNotice]=useState('');
  const controller=useRef(null),locked=useRef(true),pending=useRef(null);
  const fetchDecision=(suffix='',body=null,signal=controller.current.signal)=>decisionRegisterFetch(workspace.id,ownerKey,suffix,body,signal);

  async function load(signal){
    const [data,requests]=await Promise.all([
      fetchDecision('',null,signal),evidenceRequestFetch(workspace.id,ownerKey,'',null,signal)
    ]);
    if(signal.aborted)return;
    setListing(data);
    const used=new Set(data.records.map(r=>r.ticket_id));
    setEligible(requests.requests.filter(r=>r.state==='CLOSED_REVIEWED'&&!used.has(r.id)));
  }
  useEffect(()=>{
    const c=new AbortController();controller.current=c;locked.current=true;setBusy(true);
    load(c.signal).catch(e=>{if(!c.signal.aborted)setError(e.message)}).finally(()=>{if(!c.signal.aborted){locked.current=false;setBusy(false)}});
    return ()=>c.abort();
  },[workspace.id,ownerKey]);
  async function run(action){
    const c=controller.current;if(!c||c.signal.aborted||locked.current)return;
    locked.current=true;setBusy(true);setError('');setNotice('');
    try{await action(c.signal)}catch(e){if(!c.signal.aborted)setError(e.message)}finally{if(!c.signal.aborted){locked.current=false;setBusy(false)}}
  }
  function clearDraft(){setReview(null);setConfirm(null);setFields(blank());pending.current=null;}
  const refresh=()=>run(async signal=>{clearDraft();setTicket('');setRecord(null);await load(signal);if(!signal.aborted)setNotice('Register refreshed.');});
  const inspect=()=>run(async signal=>{clearDraft();setRecord(null);const data=await fetchDecision('/review/'+encodeURIComponent(ticket),null,signal);if(!signal.aborted)setReview(data);});
  const change=(key,value)=>{setFields(f=>({...f,[key]:value}));setConfirm(null);pending.current=null;};
  const valid=review&&fields.outcome&&fields.rationale.trim().length>=10&&fields.next_action.trim().length>=10&&fields.responsible_label.trim()&&fields.review_date;
  function prepare(){
    if(!valid)return;
    const data={ticket_id:review.id,expected_request_version:review.row_version,expected_revision:review.source_revision,
      ...fields,rationale:fields.rationale.trim(),next_action:fields.next_action.trim(),responsible_label:fields.responsible_label.trim(),confirmed:true};
    const key=JSON.stringify(data);
    if(pending.current?.key!==key)pending.current={key,payload:{id:crypto.randomUUID(),...data}};
    setConfirm(pending.current.payload);
  }
  const save=()=>run(async signal=>{
    if(!confirm||pending.current?.payload!==confirm)throw Error('Review the exact decision before saving.');
    const saved=await fetchDecision('',confirm,signal);if(signal.aborted)return;
    clearDraft();setTicket('');setNotice('Human decision recorded. Nothing was sent or executed.');
    setRecord({...saved,freshness:'not_checked'});await load(signal);
  });
  const open=entry=>run(async signal=>{clearDraft();setTicket('');const current=await fetchDecision('/'+encodeURIComponent(entry.id),null,signal);if(!signal.aborted)setRecord(current);});
  return <section className="decision-register" aria-label="Decision register">
    <header className="dr-header"><div><h2><ClipboardCheck size={21} aria-hidden="true"/> Decision register</h2><p>Turn a closed evidence review into an accountable business decision and a dated next action.</p></div><button type="button" className="tl-secondary dr-button" onClick={refresh} disabled={busy}><RefreshCw size={15} aria-hidden="true"/> Refresh</button></header>
    {listing&&!listing.durable&&<p className="dr-warning">Temporary server storage. Records may be lost on redeploy.</p>}
    {error&&<p role="alert" className="dr-warning">{error}</p>}
    <div role="status" className="dr-status">{busy?'Checking register…':notice}</div>
    <div className="dr-grid" aria-busy={busy||undefined}>
      <div className="dr-history"><h3>Recorded decisions</h3>
        {!listing?.records.length&&<p className="dr-muted">No decisions recorded. Close an evidence review in Requests to begin.</p>}
        {listing?.records.map(r=><button type="button" className="dr-row" key={r.id} disabled={busy} aria-pressed={record?.id===r.id} onClick={()=>open(r)}><span className="dr-row-main"><strong>{outcomes[r.outcome]}</strong><span>{r.next_action}</span><small>{r.responsible_label} · Review {r.review_date}</small></span><ArrowRight size={16} aria-hidden="true"/></button>)}
        {listing&&listing.records.length===listing.limit&&<p className="dr-muted">Showing latest {listing.limit} decisions.</p>}
        {record&&<article className="dr-record"><h3>{outcomes[record.outcome]} · decision record</h3><p className="dr-muted">{record.freshness==='current'?'Pinned review and source are current.':record.freshness==='not_checked'?'Saved; open this record to check source freshness.':'New evidence review required; this historic decision is not current.'}</p><dl><dt>Rationale</dt><dd>{record.rationale}</dd><dt>Next action</dt><dd>{record.next_action}</dd><dt>Responsible (label only)</dt><dd>{record.responsible_label}</dd><dt>Review date</dt><dd><CalendarDays size={14} aria-hidden="true"/> {record.review_date}</dd><dt>Evidence revision</dt><dd className="dr-revision">{record.source_revision.slice(0,12)}… · review v{record.request_version}</dd></dl><p className="dr-muted">Recorded human judgment, not certified truth. Revisit through a new review.</p></article>}
      </div>
      <div className="dr-compose"><h3>Record a decision</h3><label>Closed evidence review<select value={ticket} disabled={busy} onChange={e=>{setTicket(e.target.value);clearDraft()}}><option value="">Choose a reviewed request</option>{eligible.map(r=><option key={r.id} value={r.id}>{r.question}</option>)}</select></label><button type="button" className="tl-secondary dr-button" disabled={busy||!ticket} onClick={inspect}>Check evidence revision</button>
      {review&&<><div className="dr-evidence"><strong>{review.question}</strong><p>{review.reply_summary}</p><small>Recorded reply is unverified. Review v{review.row_version} · source {review.source_revision.slice(0,12)}…</small></div>
        <fieldset disabled={busy}><legend>Your decision</legend><div className="dr-outcomes">{Object.entries(outcomes).map(([key,value])=><label key={key}><input type="radio" name="decision-outcome" value={key} checked={fields.outcome===key} onChange={()=>change('outcome',key)}/>{value}</label>)}</div></fieldset>
        <label>Rationale<textarea maxLength={1000} rows={3} value={fields.rationale} disabled={busy} onChange={e=>change('rationale',e.target.value)} placeholder="Why this decision is appropriate; include unresolved risks."/></label>
        <label>Next action<textarea maxLength={1000} rows={2} value={fields.next_action} disabled={busy} onChange={e=>change('next_action',e.target.value)} placeholder="A concrete step someone can complete."/></label>
        <label>Responsible team (label only)<input maxLength={100} value={fields.responsible_label} disabled={busy} onChange={e=>change('responsible_label',e.target.value)}/></label>
        <label>Review date<input type="date" value={fields.review_date} disabled={busy} onChange={e=>change('review_date',e.target.value)}/></label>
        {!confirm?<button type="button" className="tl-primary dr-button" disabled={busy||!valid} onClick={prepare}>Review decision</button>:<div className="dr-confirm"><h4>Confirm {outcomes[confirm.outcome].toLowerCase()}</h4><p>{confirm.rationale}</p><p><strong>Next:</strong> {confirm.next_action}</p><p>{confirm.responsible_label} · {confirm.review_date}</p><p className="dr-muted">This creates an immutable private record. No invitation, workflow execution or external action.</p><div className="dr-controls"><button type="button" className="tl-primary dr-button" disabled={busy} onClick={save}>Confirm &amp; record</button><button type="button" className="tl-secondary dr-button" disabled={busy} onClick={()=>setConfirm(null)}>Cancel</button></div></div>}
      </>}
      </div>
    </div>
  </section>;
}
