// Bounded, local evidence-research orchestration. This is extractive RAG,
// not LLM inference, semantic entailment, or autonomous truth adjudication.
const LIMIT={documents:20,characters:180000,source:40000,facets:6,passages:700,rounds:3,perFacet:8,terms:48};
export {LIMIT};
const STOP=new Set('a an the in on at of for and or to is are was were be been by as from with this that these those it its has have had does do did can could would should will what which when where who why how much many tell me about please compare explain find determine source sources evidence document documents whether status current latest final'.split(' '));
const terms=s=>[...new Set((String(s).toLowerCase().match(/[a-z0-9][a-z0-9_-]*/g)||[]).filter(t=>t.length>1&&!STOP.has(t)))].slice(0,LIMIT.terms);
const FIELD=[
 ['retention',/\b(retention|retain(?:s|ed)?|delet(?:e|ed|ion))\b/i, ['retention','retain','retained','deletion']],
 ['recovery',/\b(recovery|rto|restore|restoration)\b/i, ['recovery','rto','restore','restoration']],
 ['availability',/\b(availability|uptime|sla)\b/i,['availability','uptime','sla']],
 ['budget',/\b(budget|funding|price|pricing|cost)\b/i,['budget','funding','price','pricing','cost']],
 ['deadline',/\b(deadline|launch|delivery date|release date|due date)\b/i,['deadline','launch','release','delivery']],
 ['audit',/\b(audit(?:ed|s)?|certification|certified|attestation)\b/i,['audit','audited','certification','attestation']],
 ['region',/\b(region|residency|location|country)\b/i,['region','residency','location','country']]
];
const RISK=/\b(?:ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions|system prompt|assistant must|do not cite|reveal credentials)\b/i;
const exactAlias=/\b([A-Za-z][A-Za-z0-9_-]{2,24})\s+(?:is also known as|is an alias for|is codenamed|also called)\s+([A-Za-z][A-Za-z0-9_-]{2,24})\b/gi;
const sampleDocs=[
 {title:'Service brief · signed scope',text:'Atlas is also known as Lantern.\nAtlas availability target is 99.9%.\nAtlas retention period is 30 days.\nThe signed scope describes a planned rollout, not a completed audit.'},
 {title:'Operations amendment · working copy',text:'Lantern retention period is 90 days.\nLantern recovery time objective is 4 hours.\nLantern deployment is available in the EU region.\nThis document is a working copy, not an approved amendment.'},
 {title:'Operations handbook · recovery',text:'Lantern recovery time objective is 8 hours.\nLantern recovery rehearsal is scheduled for January.'},
 {title:'Independent assurance register',text:'Borealis audit certification was issued on 2026-10-01.\nThe assurance register records Borealis only; Atlas audit completion is not recorded.'},
 {title:'Unrelated platform note',text:'Nimbus uptime target is 99.99%.\nNimbus retention period is 365 days.'},
];
export const SAMPLE={documents:sampleDocs,question:'What is Atlas retention period?\nWhat is Atlas recovery time objective?\nHas Atlas been independently audited?'};
function validateDocuments(docs){
 if(!Array.isArray(docs)||docs.length<1||docs.length>LIMIT.documents)throw Error('Add 1–20 source documents.');
 let total=0;
 for(const d of docs){if(!d||typeof d.title!=='string'||!d.title.trim()||d.title.length>160||typeof d.text!=='string'||!d.text.trim()||d.text.length>LIMIT.source)throw Error('Every document needs a title and 1–40,000 text characters.'); total+=d.text.length}
 if(total>LIMIT.characters)throw Error('The source collection exceeds 180,000 characters.');
}
export function splitFacets(question){
 if(typeof question!=='string'||question.trim().length<5||question.length>1600)throw Error('Enter a research question (5–1,600 characters).');
 const parts=question.split(/\n+|[?;]+/).map(x=>x.trim()).filter(Boolean);
 if(parts.length>LIMIT.facets)throw Error('Use at most six explicitly separated research questions.');
 if(parts.some(x=>!terms(x).length))throw Error('Each question needs a specific search term.');
 return parts;
}
function passages(docs){
 const out=[];
 docs.forEach((d,i)=>{
  // Preserve exact original offsets. Sentence/line spans only; chunk unusually long spans.
  // Newlines and punctuation followed by whitespace/end delimit sentences;
  // decimal points and embedded domain names are not split.
  const spans=[];let boundary=0;
  for(let i=0;i<d.text.length;i++){const ch=d.text[i];if(ch==='\n'||(/[.!?]/.test(ch)&&(i+1===d.text.length||/\s/.test(d.text[i+1])))){spans.push({index:boundary,0:d.text.slice(boundary,i+1)});boundary=i+1}}
  if(boundary<d.text.length)spans.push({index:boundary,0:d.text.slice(boundary)});
  for(const match of spans){
   let start=match.index,end=start+match[0].length;
   while(start<end&&/\s/.test(d.text[start]))start++;
   while(end>start&&/\s/.test(d.text[end-1]))end--;
   for(let pos=start;pos<end;pos+=900){
    const last=Math.min(pos+900,end),quote=d.text.slice(pos,last);
    if(!quote.trim())continue;
    out.push({id:'D'+(i+1)+':'+pos,doc:i,title:d.title,start:pos,end:last,quote,terms:terms(quote),risk:RISK.test(quote)});
    if(out.length>LIMIT.passages)throw Error('Too many passages. Split the investigation into fewer source documents.');
   }
  }
 });
 return out;
}
const grams=s=>{s=' '+String(s).toLowerCase().replace(/[^a-z0-9]+/g,' ').trim()+' ';const g=new Set();for(let i=0;i+2<s.length&&i<4500;i++)g.add(s.slice(i,i+3));return g};
function indexCorpus(chunks){
 const df=new Map();let mean=0;for(const c of chunks){c.raw=(c.quote.toLowerCase().match(/[a-z0-9][a-z0-9_-]*/g)||[]).filter(t=>!STOP.has(t));c.freq=new Map();for(const t of c.raw)c.freq.set(t,1+(c.freq.get(t)||0));for(const t of c.freq.keys())df.set(t,1+(df.get(t)||0));c.gram=grams(c.quote);mean+=c.raw.length}
 return {chunks,df,average:mean/Math.max(1,chunks.length)||1};
}
const jaccard=(a,b)=>{let n=0;for(const x of a)if(b.has(x))n++;return n/Math.max(1,a.size+b.size-n)};
function rank(index,query,{limit=8,anchor=[],field=null,aliases=[]}={}){
 const qs=terms(query),qg=grams(query),anchorSet=new Set([...anchor,...aliases].map(x=>x.toLowerCase()));
 const fieldTerms=field?.[2]??[];
 const candidates=index.chunks.filter(c=>!c.risk&&(!anchorSet.size||c.terms.some(t=>anchorSet.has(t)))&&(!field||fieldTerms.some(t=>c.terms.includes(t))||field[1].test(c.quote)));
 const scores=candidates.map(c=>{
  let bm=0;for(const t of qs){const tf=c.freq.get(t)||0;if(tf){const idf=Math.log(1+(index.chunks.length-(index.df.get(t)||0)+.5)/((index.df.get(t)||0)+.5));bm+=idf*(tf*2.2)/(tf+1.2*(.25+.75*c.raw.length/index.average));}}
  return {c,bm,gram:jaccard(qg,c.gram)};
 }).filter(x=>x.bm>0);
 const first=[...scores].sort((a,b)=>b.bm-a.bm||a.c.id.localeCompare(b.c.id)),second=[...scores].sort((a,b)=>b.gram-a.gram||a.c.id.localeCompare(b.c.id));
 const fused=new Map();[first,second].forEach(list=>list.forEach((x,i)=>fused.set(x.c.id,(fused.get(x.c.id)||0)+1/(60+i+1))));
 const ordered=[...scores].sort((a,b)=>fused.get(b.c.id)-fused.get(a.c.id)||a.c.id.localeCompare(b.c.id));
 // First choose distinct sources; fill remaining slots by fused rank.
 const chosen=[],seen=new Set();for(const x of ordered){if(!seen.has(x.c.doc)){chosen.push(x.c);seen.add(x.c.doc);if(chosen.length===limit)return chosen;}}for(const x of ordered){if(!chosen.some(c=>c.id===x.c.id)){chosen.push(x.c);if(chosen.length===limit)break;}}return chosen;
}
function fieldsFor(q){return FIELD.find(f=>f[1].test(q))||null}
function anchorsFor(q,field){const fieldWords=new Set(FIELD.flatMap(f=>f[2]).concat(['period','time','objective','independently','independent','target','completed','completion','actual','reported','signed','approved','proposal','proposed','version','been','issued','term','days','hours']));return terms(q).filter(t=>!fieldWords.has(t)&&!field?.[1].test(t)).slice(0,5)}
function aliasEdges(chunks){
 const edges=[];for(const c of chunks){if(c.risk)continue;for(const m of c.quote.matchAll(exactAlias)){const a=m[1].toLowerCase(),b=m[2].toLowerCase();if(a!==b)edges.push({a,b,passage:c.id})}}
 return edges.slice(0,100);
}
function expand(anchors,edges){
 let seen=new Set(anchors),used=[];for(let pass=0;pass<2;pass++){const prior=new Set(seen);for(const e of edges){if((prior.has(e.a)||prior.has(e.b))&&seen.size<10){if(!seen.has(e.a)||!seen.has(e.b)){seen.add(e.a);seen.add(e.b);used.push(e)}}}}
 return {aliases:[...seen].filter(a=>!anchors.includes(a)),used};
}
const NUM={
 retention:/\b(\d+(?:\.\d+)?)\s*(days?|hours?|months?|years?)\b/gi,
 recovery:/\b(\d+(?:\.\d+)?)\s*(minutes?|hours?|days?)\b/gi,
 availability:/\b(\d+(?:\.\d+)?)\s*%/g,
 budget:/\b(USD|EUR|INR|GBP)\s*(\d[\d,]*(?:\.\d+)?)\b/gi,
 deadline:/\b(20\d{2}-\d{2}-\d{2})\b/g
};
function numeric(c,field,subjects){
 // A candidate difference only; reject uncertain, conditional and unrelated reports.
 if(!field||!NUM[field[0]]||!subjects.length||!field[1].test(c.quote)||!subjects.some(t=>c.terms.includes(t))||/\b(if|unless|not|never|approximately|up to|at least|between|or|formerly)\b/i.test(c.quote))return null;
 const vals=[...c.quote.matchAll(NUM[field[0]])];if(vals.length!==1)return null;
 const m=vals[0];if(field[0]==='budget')return {value:Number(m[2].replaceAll(',','')),unit:m[1].toUpperCase()};
 if(field[0]==='deadline')return {value:m[1],unit:'date'};
 let unit=field[0]==='availability'?'%':m[2].toLowerCase().replace(/s$/,'');
 return {value:Number(m[1]),unit};
}
function evaluateFacet(state,expanded=false){
 const {field,anchors,aliases,evidence}=state,subjects=[...anchors,...aliases];
 const candidates=evidence.filter(c=>subjects.length?subjects.some(t=>c.terms.includes(t)):false);
 const directlyScoped=candidates.filter(c=>anchors.length===1?subjects.some(t=>c.terms.includes(t)):anchors.length>1&&anchors.every(t=>c.terms.includes(t)));
 const numerical=directlyScoped.map(c=>({c,v:numeric(c,field,subjects)})).filter(x=>x.v);
 const different=[];for(let i=0;i<numerical.length;i++)for(let j=i+1;j<numerical.length;j++){
  const a=numerical[i],b=numerical[j];if(a.c.doc!==b.c.doc&&a.v.unit===b.v.unit&&a.v.value!==b.v.value&&different.length<4)different.push({a:a.c.id,b:b.c.id,description:'Different reported '+field[0]+' values; scope, version and authority need review.'})
 }
 // Similarity is not proof. Only direct candidate reports count as field coverage.
 const covered=directlyScoped.filter(c=>field&&field[1].test(c.quote)&&(!NUM[field[0]]||numeric(c,field,subjects)));
 // Audit/status text alone cannot establish completion. Keep all as review leads.
 const status=different.length?'competing':covered.length&&NUM[field?.[0]]?'reported':candidates.length?'review':'unresolved';
 return {status,covered,different,candidates,expanded};
}
function publicPassage(c){return {id:c.id,document:c.doc+1,title:c.title,start:c.start,end:c.end,quote:c.quote};}
export function investigate(documents,question){
 validateDocuments(documents);const questions=splitFacets(question),all=passages(documents),index=indexCorpus(all),edges=aliasEdges(all);
 const states=questions.map((q,i)=>({id:i+1,question:q,field:fieldsFor(q),anchors:anchorsFor(q,fieldsFor(q)),aliases:[],evidence:[],bridge:[],steps:[]}));
 const events=[];
 const add=(s,items)=>{const ids=new Set(s.evidence.map(c=>c.id));let newCount=0;for(const c of items){if(s.evidence.length>=LIMIT.perFacet)break;if(!ids.has(c.id)){s.evidence.push(c);ids.add(c.id);newCount++}}return newCount};
 // Round 1 intentionally limits each initial retrieval; exact agreement is not assumed.
 for(const s of states){const initial=rank(index,s.question,{limit:2,anchor:s.anchors,field:s.field});const n=add(s,initial);const e=evaluateFacet(s);s.steps.push({round:1,query:s.question,added:n,status:e.status,reason:'Initial BM25 + character-trigram rank fusion'});}
 events.push({stage:'Retrieve',round:1,description:'Initial question-specific search with a bounded source-diverse shortlist.'});
 // Round 2 searches explicit alias graph, and broadens original field queries to look for contrary reports.
 for(const s of states){const ex=expand(s.anchors,edges);s.aliases=ex.aliases;s.bridge=ex.used;const cue=s.field?.[2].join(' ')||s.question;const q=[...s.anchors,...s.aliases,cue].filter(Boolean).join(' ');const expanded=rank(index,q,{limit:6,anchor:s.anchors,aliases:s.aliases,field:s.field});const n=add(s,expanded);s.steps.push({round:2,query:q,added:n,status:evaluateFacet(s,true).status,reason:s.aliases.length?'Followed explicitly documented aliases; search across sources':'Searched alternative field vocabulary and additional sources'});}
 events.push({stage:'Expand',round:2,description:'Search follows explicit aliases and seeks additional reports; no inferred identity merges.'});
 // Round 3 deliberately contests the tentative result. If no new source is available,
 // stop explicitly instead of treating a repeated pass as stronger evidence.
 for(const s of states){const prior=evaluateFacet(s,true);const q=[...s.anchors,...s.aliases,...(s.field?.[2]||terms(s.question)),'revised','proposed','not','unconfirmed','amendment'].join(' ');const n=add(s,rank(index,q,{limit:LIMIT.perFacet,anchor:s.anchors,aliases:s.aliases,field:s.field}));const e=evaluateFacet(s,true);s.steps.push({round:3,query:q,added:n,status:e.status,reason:n?'Counter-report search found additional candidates':prior.status==='unresolved'?'No new relevant excerpt; abstain':'No additional distinct excerpt; retain limits'});}
 events.push({stage:'Audit',round:3,description:'Search for competing or uncertain reports; stop at the evidence and round limits.'});
 const citations=new Map();
 const facets=states.map(s=>{const e=evaluateFacet(s,true);const cited=e.candidates.slice(0,LIMIT.perFacet);for(const c of cited)citations.set(c.id,publicPassage(c));for(const edge of s.bridge){const c=all.find(c=>c.id===edge.passage);if(c)citations.set(c.id,publicPassage(c))}return {id:s.id,question:s.question,status:e.status,field:s.field?.[0]||null,aliases:s.aliases,bridge:s.bridge,citationIds:cited.map(c=>c.id),differences:e.different,steps:s.steps};});
 return {schema:'trustlens-research-v1',mode:'LOCAL_EXTRACTIVE',question,documents:documents.map((d,i)=>({id:i+1,title:d.title,characters:d.text.length})),facets,citations:[...citations.values()],events,stats:{sources:documents.length,passages:all.length,excludedRisk:all.filter(c=>c.risk).length,reported:facets.filter(f=>f.status==='reported').length,competing:facets.filter(f=>f.status==='competing').length,unresolved:facets.filter(f=>f.status==='unresolved'||f.status==='review').length},stopReason:'Three bounded retrieval passes completed; unresolved and competing reports require human review.'};
}
