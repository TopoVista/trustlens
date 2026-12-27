export const CALLBACK_PATH='/google-calendar-callback.html';
export const GOOGLE_SCOPE='https://www.googleapis.com/auth/calendar.app.created';
export const storageKey=(owner,workspace)=>'trustlens:calendar:'+JSON.stringify([owner,workspace]);
export function consentUrl(raw,origin){
 const url=new URL(raw); const p=url.searchParams;
 const allowed=['client_id','redirect_uri','response_type','scope','state','code_challenge','code_challenge_method','access_type','prompt','include_granted_scopes'];
 if([...p.keys()].some(k=>!allowed.includes(k))||allowed.some(k=>p.getAll(k).length!==1)||!p.get('client_id')||p.get('access_type')!=='online'||p.get('prompt')!=='consent'||p.get('include_granted_scopes')!=='false')throw Error('Calendar authorization could not be verified.');
 if(url.origin!=='https://accounts.google.com'||url.pathname!=='/o/oauth2/v2/auth'||url.username||url.password||url.hash||p.get('redirect_uri')!==origin+CALLBACK_PATH||p.get('scope')!==GOOGLE_SCOPE||p.get('response_type')!=='code'||p.get('code_challenge_method')!=='S256'||!p.get('code_challenge')||p.getAll('state').length!==1||!p.get('state')||p.get('state').length<20||p.get('state').length>128)throw Error('Calendar authorization could not be verified.');
 return {url:url.href,state:p.get('state')};
}
export function matchingCallback(event,origin,popup,pending,now=Date.now()){
 if(!pending||pending.expires<=now||event.origin!==origin||event.source!==popup||event.data?.type!=='trustlens-google-calendar-callback'||event.data.state!==pending.state)return null;
 if(event.data.error)return {error:true};
 if(typeof event.data.code!=='string'||!event.data.code||event.data.code.length>4096)return null;
 return {state:pending.state,code:event.data.code};
}
export function reviewedConfirmation(preview,ticket){
 if(!preview||!ticket||preview.version!==ticket.row_version||preview.event?.start?.date!==ticket.due_date||!/^([a-f0-9]{64})$/.test(preview.review_hash||''))throw Error('Calendar preview changed. Review again.');
 return {ticket_id:ticket.id,expected_version:ticket.row_version,review_hash:preview.review_hash};
}
