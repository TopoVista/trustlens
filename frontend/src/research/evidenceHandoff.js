// Local, explicitly reviewed evidence requests. No mail, network or calendar writes.
import {investigate,LIMIT} from './engine.js';
import {assessReadiness} from './decisionMemo.js';
const unresolved=new Set(['unresolved','review','competing']);
const boundaries=/^(?:19\d\d|20\d\d|2100)-\d\d-\d\d$/;
const normalize=(x,n)=>String(x??'').replace(/[\r\n]+/g,' ').trim().slice(0,n);
const exact=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const corpus=docs=>docs.map(({title,text})=>({title,text}));
export function unresolvedFacets(result){return result?.facets?.filter(f=>unresolved.has(f.status))??[]}
export function createTicket(result,documents,questionId,id=globalThis.crypto.randomUUID()){
 const facet=unresolvedFacets(result).find(f=>f.id===questionId);
 if(!facet||!exact(investigate(documents,result.question),result))throw Error('Select an unresolved question from a current investigation.');
 if(!/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i.test(id))throw Error('Invalid reference.');
 return {id:'TL-'+id.toUpperCase(),questionId,question:facet.question,inquiry:result.question,baseline:corpus(documents),result,owner:'',due:'',state:'REVIEW_NEEDED'};
}
export function updateTicket(ticket,key,value){
 if(key==='owner')return {...ticket,owner:normalize(value,100)};
 if(key==='due'){if(value&&(!boundaries.test(value)||!Number.isFinite(Date.parse(value))||new Date(value).toISOString().slice(0,10)!==value))throw Error('Choose a valid date.');return {...ticket,due:value};}
 throw Error('Unsupported field.');
}
export function emailDraft(ticket){return ['Subject: Evidence request ['+ticket.id+']','','Hello,','','Could you please provide the authoritative source, version, date and scope for this question?',ticket.question,'','Reference: '+ticket.id,ticket.due?'Requested by: '+ticket.due:'', 'Thank you.'].filter((s,i)=>s||i<8).join('\n');}
function current(ticket,result,documents){
 if(ticket.state!=='REVIEW_NEEDED'||!exact(ticket.result,result)||!exact(ticket.baseline,corpus(documents)))throw Error('The evidence changed; start a new request.');
}
const STOP=new Set('what which where when how does did has have been are was were the and for from with this that there about please reference'.split(' '));
const terms=s=>new Set((s.toLowerCase().match(/[a-z0-9][a-z0-9_-]*/g)||[]).filter(w=>w.length>2&&!STOP.has(w)));
export function stageReply(ticket,reply,result,documents){
 current(ticket,result,documents);
 const text=String(reply??'').trim(), lines=text.split(/\r?\n/);
 if(!lines.includes('Reference: '+ticket.id))throw Error('Include an exact standalone Reference line from the draft.');
 const body=lines.filter(x=>x!=='Reference: '+ticket.id).join('\n').trim();
 if(body.length<24||body.length>LIMIT.source||documents.some(d=>d.text.trim()===body))throw Error('Use a new, substantive source reply within 40,000 characters.');
 const qt=terms(ticket.question),rt=terms(body);
 if(![...qt].some(w=>rt.has(w)))throw Error('The candidate does not contain a specific term from the question.');
 if(documents.length>=LIMIT.documents||documents.reduce((n,d)=>n+d.text.length,body.length)>LIMIT.characters)throw Error('This reply exceeds the investigation limits.');
 const candidate={title:'Unverified reply — '+ticket.id,text:body};
 const nextDocs=[...corpus(documents),candidate],after=investigate(nextDocs,ticket.inquiry);
 return {candidate,documents:nextDocs,after,beforeStatus:assessReadiness(result).status,afterStatus:assessReadiness(after).status,facets:after.facets.map(f=>({id:f.id,question:f.question,before:result.facets.find(x=>x.id===f.id)?.status,after:f.status,citations:after.citations.filter(c=>f.citationIds.includes(c.id)&&c.document===nextDocs.length)}))};
}
export function applyReply(ticket,staged,reply,result,documents){
 const verified=stageReply(ticket,reply,result,documents);
 if(!exact(staged,verified))throw Error('The staged candidate changed. Review again.');
 return {documents:verified.documents,ticket:{...ticket,state:'REPLY_ADDED_REVIEW_REQUIRED'}};
}
export function handoffPacket(ticket,staged=null){
 return {schema:'trustlens-evidence-request-v1',id:ticket.id,question:ticket.question,owner:ticket.owner,due:ticket.due,state:ticket.state,notice:'Local unverified evidence request. No email sent or approval implied.',preview:staged?{beforeStatus:staged.beforeStatus,afterStatus:staged.afterStatus,facets:staged.facets}:null};
}
