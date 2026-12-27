import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
import {checkedFixtureConsent,matchingFixtureCallback,reviewForm,receiptMessage,statusLabel,canUseFixture,CALLBACK_PATH,SCOPES} from './workspaceMCPReview.js';
const origin='https://trustlens-alpha.vercel.app';
const state='synthetic-state-123456789';
const params=new URLSearchParams({client_id:'synthetic-client',redirect_uri:origin+CALLBACK_PATH,response_type:'code',
 scope:'openid email '+SCOPES.gmail,state,nonce:'synthetic-nonce-1234567890',code_challenge:'a'.repeat(43),
 code_challenge_method:'S256',access_type:'online',prompt:'consent select_account',include_granted_scopes:'false'});
const consent='https://accounts.google.com/o/oauth2/v2/auth?'+params;
test('exact separate callback, nonce, scopes and PKCE are pinned',()=>{
 assert.equal(checkedFixtureConsent(consent,origin,'gmail').state,state);
 for(const bad of [consent+'&state=duplicate',consent.replace('accounts.google.com','accounts.google.com.invalid'),
  consent.replace('S256','plain'),consent.replace('gmail.send.self','gmail.send'),consent.replace('trustlens-alpha.vercel.app','attacker.invalid'),
  consent.replace('select_account','none')])assert.throws(()=>checkedFixtureConsent(bad,origin,'gmail'),/Unsupported/);
 assert.throws(()=>checkedFixtureConsent(consent,origin,'calendar'));
});
test('only current popup, owner, workspace, service and state can complete',()=>{
 const popup={};const context={owner:'owner',workspace:'space',service:'gmail'};
 const pending={...context,state,expires:500};
 const event={origin,source:popup,data:{type:'trustlens-google-workspace-mcp-callback',state,code:'fixture-code',error:false}};
 assert.deepEqual(matchingFixtureCallback(event,origin,popup,pending,context,100),{state,code:'fixture-code'});
 for(const bad of [{...event,source:{}},{...event,origin:'https://other.invalid'},{...event,data:{...event.data,state:'wrong'}}])assert.equal(matchingFixtureCallback(bad,origin,popup,pending,context,100),null);
 for(const bad of [{...context,owner:'other'},{...context,workspace:'other'},{...context,service:'calendar'}])assert.equal(matchingFixtureCallback(event,origin,popup,pending,bad,100),null);
 assert.equal(matchingFixtureCallback(event,origin,popup,pending,context,500),null);
 assert.equal(matchingFixtureCallback(event,origin,popup,null,context,100),null);
});
test('callback strips parameters and posts only to its own origin',()=>{
 const html=readFileSync(new URL('../../public/google-workspace-mcp-callback.html',import.meta.url),'utf8');
 const script=html.match(/<script>([\s\S]*?)<\/script>/)[1];
 const calls=[];
 vm.runInNewContext(script,{URLSearchParams,location:{origin,pathname:CALLBACK_PATH,search:'?state='+state+'&code=fixture-code'},
 history:{replaceState:(...args)=>calls.push(['strip',...args])},window:{opener:{postMessage:(...args)=>calls.push(['post',...args])},close:()=>calls.push(['close'])}});
 assert.equal(calls[0][0],'strip');assert.equal(calls[0][3],CALLBACK_PATH);
 assert.equal(calls[1][0],'post');assert.equal(calls[1][2],origin);
 assert.equal(calls[1][1].type,'trustlens-google-workspace-mcp-callback');assert.equal(calls[1][1].code,'fixture-code');
});
test('provider approval only accepts single-use allow/deny; labels remain text',()=>{
 const response={synthetic:true,state:'awaiting_human',form_digest:'a'.repeat(64),form:{message:'<script>fixture</script>',question:'Allow?',choices:[{value:'ALLOW_ONCE',label:'Once'},{value:'DENY_ONCE',label:'No'}]}};
 assert.equal(reviewForm(response).message,'<script>fixture</script>');
 assert.throws(()=>reviewForm({...response,form:{...response.form,choices:[{value:'ALLOW_TOOL_ALWAYS',label:'always'},response.form.choices[1]]}}),/Unsupported/);
 assert.throws(()=>reviewForm({...response,form_digest:'forged'}));
});
test('disabled and unknown states never claim delivery or connection',()=>{
 assert.equal(statusLabel({mode:'disabled',live_connected:false}),'Not enabled');
 assert.match(receiptMessage({status:'awaiting_human'}),/Waiting/);
 assert.match(receiptMessage({status:'uncertain'}),/uncertain/);
 assert.match(receiptMessage({status:'completed_unverified'}),/no real delivery/);
 assert.equal(canUseFixture({mode:'disabled',live_connected:false},null),false);
 assert.equal(canUseFixture({mode:'synthetic fixture',live_connected:false,fixture_ready:true},null),false);
 assert.equal(canUseFixture({mode:'synthetic fixture',live_connected:false,fixture_ready:true},{synthetic:true,open(){},showConsent(){}}),true);
});
test('mount only renders provider prompt as JSX text and no window.open navigation',()=>{
 const component=readFileSync(new URL('../components/WorkspaceMCPReview.jsx',import.meta.url),'utf8');
 assert.match(component,/\{form\.message\}/);assert.doesNotMatch(component,/dangerouslySetInnerHTML|window\.open\(|location\.replace\(/);
 const parent=readFileSync(new URL('../components/PrivateEvidenceRequests.jsx',import.meta.url),'utf8');
 assert.match(parent,/<WorkspaceMCPReview/);
});
const apiSource=readFileSync(new URL('../api.js',import.meta.url),'utf8').replace('import.meta.env.VITE_API_URL','"http://fixture.invalid"');
const api=await import('data:text/javascript;base64,'+Buffer.from(apiSource).toString('base64'));
test('API refuses invalid service, anonymous or changed owner and never puts code in URL',async()=>{
 const captured=[];globalThis.fetch=async(url,options)=>{captured.push({url,options});return {ok:true,json:async()=>({synthetic:true})}};
 api.setAuthContext('owner',async()=>null);
 await assert.rejects(()=>api.workspaceMCPFetch('space','owner','gmail'),/Verified/);
 api.setAuthContext('owner',async()=> 'fixture-token');
 await assert.rejects(()=>api.workspaceMCPFetch('space','other','gmail'),/changed/);
 await assert.rejects(()=>api.workspaceMCPFetch('space','owner','drive'),/Invalid/);
 await api.workspaceMCPFetch('space','owner','gmail','/complete',{state,code:'fixture-code'});
 assert.equal(captured.length,1);assert.match(captured[0].url,/workspace-mcp\/gmail\/complete$/);
 assert.doesNotMatch(captured[0].url,/fixture-code/);assert.equal(captured[0].options.cache,'no-store');
 api.setAuthContext(null);
});
