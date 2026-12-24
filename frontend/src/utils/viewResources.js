/** View-scoped scheduling; no polling, provider actions, or cross-owner cache. */
const RESOURCES=Object.freeze({
 query:['documents'],documents:['documents'],health:['health','discoveries'],
 graph:['graph','entities','timeline'],rules:['rules']
});
export function resourcesForView(view){return Object.hasOwn(RESOURCES,view)?[...RESOURCES[view]]:[];}
export function createViewLoader(fetchers){
 let scope=null,epoch=0;const entries=new Map();
 const reset=(next)=>{scope=next;epoch++;entries.clear();};
 return {
  reset,
  async load(view,{scope:requested,workspaceId,current,onUpdate,force=false}){
   if(!current())return;
   if(scope!==requested)reset(requested);
   const runEpoch=epoch;
   await Promise.all(resourcesForView(view).map(name=>{
    const prior=entries.get(name);
    if(!force&&prior?.state==='ready')return;
    if(!force&&prior?.state==='loading')return prior.promise;
    const token={state:'loading'};
    entries.set(name,token);
    const valid=()=>current()&&scope===requested&&epoch===runEpoch&&entries.get(name)===token;
    onUpdate(name,'loading');
    token.promise=Promise.resolve().then(()=>{
     if(!valid())return undefined;
     return fetchers[name](workspaceId);
    }).then(value=>{
     if(valid()){token.state='ready';onUpdate(name,'ready',value);}
    }).catch(()=>{
     if(valid()){token.state='error';onUpdate(name,'error');}
    });
    return token.promise;
   }));
  }
 };
}
