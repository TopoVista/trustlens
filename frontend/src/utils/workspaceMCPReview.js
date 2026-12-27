export const CALLBACK_PATH='/google-workspace-mcp-callback.html';
export const SCOPES={
 gmail:'https://www.googleapis.com/auth/gmail.send.self',
 calendar:'https://www.googleapis.com/auth/calendar.events'
};
const STATE=/^[A-Za-z0-9_-]{20,128}$/;
const DIGEST=/^[a-f0-9]{64}$/;
export function checkedFixtureConsent(value,origin,service){
 const url=new URL(value); const p=url.searchParams;
 const fields=['client_id','redirect_uri','response_type','scope','state','nonce','code_challenge','code_challenge_method','access_type','prompt','include_granted_scopes'];
 if(url.origin!=='https://accounts.google.com'||url.pathname!=='/o/oauth2/v2/auth'||url.username||url.password||url.hash||
   !SCOPES[service]||[...p.keys()].some(k=>!fields.includes(k))||fields.some(k=>p.getAll(k).length!==1)||
   p.get('redirect_uri')!==origin+CALLBACK_PATH||p.get('scope')!=='openid email '+SCOPES[service]||
   p.get('response_type')!=='code'||p.get('access_type')!=='online'||p.get('include_granted_scopes')!=='false'||
   p.get('prompt')!=='consent select_account'||p.get('code_challenge_method')!=='S256'||
   !STATE.test(p.get('state')||'')||!STATE.test(p.get('nonce')||'')||!/^[A-Za-z0-9_-]{43}$/.test(p.get('code_challenge')||'')||
   !p.get('client_id'))throw Error('Unsupported Workspace consent fixture.');
 return {url:url.href,state:p.get('state')};
}
export function matchingFixtureCallback(event,origin,popup,pending,context,now=Date.now()){
 if(!popup||!pending||pending.expires<=now||event.origin!==origin||event.source!==popup||
   pending.owner!==context.owner||pending.workspace!==context.workspace||pending.service!==context.service||
   event.data?.type!=='trustlens-google-workspace-mcp-callback'||event.data.state!==pending.state)return null;
 if(event.data.error===true)return {error:true};
 if(event.data.error!==false||typeof event.data.code!=='string'||!event.data.code||event.data.code.length>4096)return null;
 return {state:pending.state,code:event.data.code};
}
export function reviewForm(value){
 if(value?.synthetic!==true||value.state!=='awaiting_human'||!DIGEST.test(value.form_digest||'')||
  !value.form||typeof value.form.message!=='string'||typeof value.form.question!=='string'||
  value.form.message.length>8192||value.form.question.length>8192||!Array.isArray(value.form.choices)||
  value.form.choices.length!==2||new Set(value.form.choices.map(c=>c?.value)).size!==2||
  value.form.choices.some(c=>!['ALLOW_ONCE','DENY_ONCE'].includes(c?.value)||typeof c.label!=='string'||!c.label||c.label.length>8192))
  throw Error('Unsupported provider review. No repeat action will be attempted.');
 return {message:value.form.message,question:value.form.question,choices:value.form.choices,digest:value.form_digest};
}
export function receiptMessage(receipt){
 if(!receipt)return '';
 return ({
 reserved:'Reserved; outcome not known. Do not repeat.',
 awaiting_human:'Waiting for explicit provider review. If the session ended, inspect this record rather than repeating.',
 uncertain:'Delivery outcome uncertain. No automatic retry.',
 completed_unverified:'Synthetic protocol finished; no real delivery has been verified.',
 provider_error:'Provider fixture returned an error. No action confirmed.'
 })[receipt.status]||'Unknown outcome. Do not repeat.';
}
export function statusLabel(status){
 if(!status)return 'Checking availability…';
 if(status.live_connected!==false||status.mode!=='synthetic fixture')return 'Not enabled';
 return ({pending:'Waiting for callback fixture',review:'Review verified fixture identity',linked:'Fixture linked',disconnected:'Fixture disconnected'})[status.phase]||'Fixture disconnected';
}
export function canUseFixture(status,driver){
 return status?.live_connected===false&&status.mode==='synthetic fixture'&&status.fixture_ready===true&&
  driver?.synthetic===true&&typeof driver.open==='function'&&typeof driver.showConsent==='function';
}
