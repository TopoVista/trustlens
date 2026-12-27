// Explicit local-only Web Speech path; no remote fallback, package install,
// recording export, or external provider. Transcript becomes editable text only.
export const SPEECH_LIMIT_MS=30000;
export const CHECK_LIMIT_MS=5000;
export const LOCAL_LANG='en-US';
export function supportsLocalRecognition(Recognition){
 return typeof Recognition==='function'&&typeof Recognition.available==='function'&&'processLocally' in Recognition.prototype;
}
export function createLocalDictation({Recognition,onState=()=>{},onTranscript=()=>{},schedule=setTimeout,unschedule=clearTimeout}){
 let token=0,active=null,timer=null,segments=new Map(),phase='idle',closed=false;
 const clear=()=>{if(timer!==null){unschedule(timer);timer=null;}};
 const emit=(state,message='')=>{phase=state;if(!closed)onState({state,message});};
 function finish({commit=false,message='',abort=true}={}){
  ++token;clear();
  const r=active;active=null;
  if(r){r.onresult=null;r.onend=null;r.onerror=null;try{if(abort)r.abort()}catch{}}
  const text=[...segments.entries()].sort((a,b)=>a[0]-b[0]).map(x=>x[1]).join(' ').trim().slice(0,4000);
  segments=new Map();
  if(commit&&text&&!closed)onTranscript(text);
  emit('idle',message|| (commit?(text?'Transcript added to your editable draft.':'No final speech recognized.'):'Dictation cancelled.'));
 }
 async function start(){
  if(closed||phase!=='idle')return;
  if(!supportsLocalRecognition(Recognition)){emit('idle','On-device dictation is unavailable in this browser. Type your question instead.');return;}
  const own=++token;segments=new Map();emit('checking','Checking local English speech recognition…');
  timer=schedule(()=>{if(token===own)finish({message:'Local speech availability check timed out.'})},CHECK_LIMIT_MS);
  try{
   const availability=await Recognition.available({langs:[LOCAL_LANG],processLocally:true});
   if(closed||own!==token)return;
   clear();
   if(availability!=='available'){finish({message:'English on-device recognition is not installed or available. No audio was sent. Type instead.'});return;}
   const r=new Recognition();
   if(!('processLocally' in r))throw Error('Local-only recognition is unsupported.');
   r.processLocally=true;
   if(r.processLocally!==true)throw Error('Local-only recognition could not be enabled.');
   active=r;r.lang=LOCAL_LANG;r.interimResults=false;r.continuous=true;
   r.onresult=e=>{
    if(token!==own||closed)return;
    for(let i=e.resultIndex;i<e.results.length&&i<100;i++){const item=e.results[i];if(item.isFinal&&item[0]?.transcript)segments.set(i,String(item[0].transcript).slice(0,400));}
   };
   r.onend=()=>{if(token===own)finish({commit:true,abort:false})};
   r.onerror=()=>{if(token===own)finish({message:'Local speech recognition stopped. No transcript was added.'})};
   emit('listening','Listening on this device (30 seconds maximum).');
   timer=schedule(()=>{if(token===own)finish({commit:true,message:'30-second limit reached. Any final recognized words were added to the draft.'})},SPEECH_LIMIT_MS);
   r.start();
  }catch{if(own===token)finish({message:'On-device recognition could not start. No cloud fallback was used.'})}
 }
 function stop(){
  if(phase!=='listening'||!active)return;
  try{emit('finishing','Finishing local speech recognition…');active.stop()}catch{finish({commit:true})}
 }
 function cancel(){if(phase!=='idle')finish({message:'Dictation cancelled; no transcript was added.'});}
 function dispose(){closed=true;finish();}
 return {start,stop,cancel,dispose};
}
