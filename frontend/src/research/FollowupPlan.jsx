import React,{useState} from 'react';
import {CalendarDays,ChevronLeft,ChevronRight,Download} from 'lucide-react';
import {generatePlan,updateTask,reviewFingerprint,calendarDays,calendarFile,monthKey,shiftMonth,validDay,MIN_DATE,MAX_DATE} from './followupPlan.js';
const readableDay=day=>day?new Intl.DateTimeFormat(undefined,{dateStyle:'medium',timeZone:'UTC'}).format(new Date(day+'T00:00:00Z')):'No due date';
const localDay=()=>{const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-')};
export default function FollowupPlan({result,reviews,synthetic,onDownload,onQuestion}){
 const [anchor,setAnchor]=useState(''),[plan,setPlan]=useState(null),[month,setMonth]=useState(''),[selected,setSelected]=useState(''),[error,setError]=useState('');
 const dirty=plan&&(plan.reviewFingerprint!==reviewFingerprint(result,reviews)||plan.anchor!==anchor);
 const tasks=plan?.tasks||[];
 const ordered=[...tasks].sort((a,b)=>(a.due||'9999').localeCompare(b.due||'9999')||a.questionId-b.questionId);
 const visible=selected?ordered.filter(t=>t.due===selected):ordered;
 function generate(){
  try{const next=generatePlan(result,reviews,anchor,crypto.randomUUID());setPlan(next);setMonth(monthKey(anchor));setSelected('');setError('')}
  catch(e){setError(e.message)}
 }
 function edit(id,key,value){try{setPlan(updateTask(plan,id,key,value));setError('');if(key==='due'&&value){setMonth(monthKey(value));setSelected('')}}catch(e){setError(e.message)}}
 const download=(ics)=>{try{if(dirty)throw Error('Refresh the draft against the latest review first.');if(ics)onDownload(calendarFile(plan),'trustlens-followup-draft.ics','text/calendar');else onDownload({schema:plan.schema,anchor:plan.anchor,synthetic:Boolean(synthetic),tasks:plan.tasks,notice:'Draft only; owners and dates require human confirmation.'},'trustlens-followup-draft.json');setError('')}catch(e){setError(e.message)}};
 return <details className="followup-plan">
 <summary><CalendarDays size={18}/><span>Plan follow-up work</span>{plan&&<small>{tasks.filter(t=>!t.done).length} open</small>}</summary>
 <p>Turn unresolved evidence and human review actions into a local draft plan. Proposed dates are planning suggestions, not source deadlines. Nothing is booked, assigned or sent.</p>
 <div className="followup-plan-controls"><label>Planning start date<input type="date" min={MIN_DATE} max={MAX_DATE} value={anchor} onChange={e=>setAnchor(e.target.value)}/></label><button className="research-secondary" type="button" onClick={()=>setAnchor(localDay())}>Use today</button><button className="research-primary" type="button" disabled={!validDay(anchor)} onClick={generate}>{plan?'Replace draft (clears edits)':'Generate draft plan'}</button></div>
 {error&&<p role="alert" className="research-error">{error}</p>}
 {plan&&<><p role="status" className={dirty?'research-error':'research-small'}>{dirty?'Reviews or start date changed. Replace the draft before exporting. Existing edits remain until replaced.':synthetic?'Synthetic sample plan — not a real case.':'Draft saved only in this tab. Editing sources or rerunning clears the plan.'}</p>
 {tasks.length===0?<p>No open evidence gaps or recorded actions to plan. You can add a next action in human review, then replace the draft.</p>:<>
 <div className="followup-plan-calendar">
  <div className="followup-calendar-header"><button className="research-secondary" type="button" aria-label="Previous month" onClick={()=>{setMonth(m=>shiftMonth(m,-1));setSelected('')}}><ChevronLeft size={16}/></button><h4>{new Intl.DateTimeFormat(undefined,{month:'long',year:'numeric',timeZone:'UTC'}).format(new Date(month+'-01T00:00:00Z'))}</h4><button className="research-secondary" type="button" aria-label="Next month" onClick={()=>{setMonth(m=>shiftMonth(m,1));setSelected('')}}><ChevronRight size={16}/></button></div>
  <div className="followup-calendar-grid" aria-label="Monthly follow-up calendar">{['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map(day=><span className="followup-weekday" key={day}>{day}</span>)}{calendarDays(month).map((day,i)=>{const count=tasks.filter(t=>t.due===day&&!t.done).length;return day?<button key={day} type="button" aria-label={readableDay(day)+', '+count+' open follow-ups'} aria-pressed={selected===day} onClick={()=>setSelected(s=>s===day?'':day)} className={count?'has-tasks':''}><span>{Number(day.slice(-2))}</span>{count>0&&<small>{count}</small>}</button>:<span aria-hidden="true" key={'empty'+i}/>})}</div>
 </div>
 <div className="followup-agenda">
  <div className="research-section-head"><h4>{selected?'Agenda · '+readableDay(selected):'All follow-ups'}</h4>{selected&&<button className="research-link" onClick={()=>setSelected('')} type="button">Show all</button>}</div>
  {!visible.length&&<p>No follow-ups on this date.</p>}
  {visible.map(task=><article className="followup-task" key={task.id}><div className="followup-task-title"><button type="button" className="research-link" onClick={()=>onQuestion(task.questionId)}>Q{task.questionId}: {task.question}</button><label className="followup-check"><input type="checkbox" checked={task.done} onChange={e=>edit(task.id,'done',e.target.checked)}/> Done</label></div><p>Source status: {task.retrievalStatus} · References: {task.sourceIds.join(', ')||'No citations found'}</p><div className="research-review-grid"><label>Owner for Q{task.questionId}<input value={task.owner} maxLength={100} placeholder="Unassigned" onChange={e=>edit(task.id,'owner',e.target.value)}/></label><label>Due date for Q{task.questionId}<input type="date" min={MIN_DATE} max={MAX_DATE} value={task.due} onChange={e=>edit(task.id,'due',e.target.value)}/></label></div><label>Next action for Q{task.questionId}<textarea rows={2} value={task.action} maxLength={400} onChange={e=>edit(task.id,'action',e.target.value)}/></label></article>)}
 </div>
 <div className="research-actions"><button type="button" className="research-secondary" disabled={dirty} onClick={()=>download(false)}><Download size={14}/> Draft plan JSON</button><button type="button" className="research-secondary" disabled={dirty||!tasks.some(t=>!t.done&&t.due)} onClick={()=>download(true)}><Download size={14}/> Calendar file (.ics)</button></div>
 <p className="research-small">Calendar export includes only generic tentative Q-number events for unfinished, dated tasks. No question text, sources, owners or notes; import it manually. JSON includes private question and task details, so check it before sharing.</p>
 </>}
 </>}
 </details>
}
