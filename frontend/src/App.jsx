import React, { useEffect, useLayoutEffect, useState, useRef } from 'react';
import { useAuth, useUser } from '@clerk/clerk-react';
import {
  Activity, AlertCircle, ArrowUpRight, Compass, FileText, GitBranch,
  HardDrive, Layers, ShieldCheck, Sliders, Sparkles
} from 'lucide-react';
import KnowledgeHeader from './components/KnowledgeHeader.jsx';
import QueryConsole from './components/QueryConsole.jsx';
import SpecialistCanvas from './components/SpecialistCanvas.jsx';
import AnswerContractPanel from './components/AnswerContractPanel.jsx';
import HealthAuditDashboard from './components/HealthAuditDashboard.jsx';
import KnowledgeGraphTimeline from './components/KnowledgeGraphTimeline.jsx';
import KnowledgeMap from './components/KnowledgeMap.jsx';
import DocumentLibrary from './components/DocumentLibrary.jsx';
import SemanticRulesManager from './components/SemanticRulesManager.jsx';
import IngestionModal from './components/IngestionModal.jsx';
import ArchitectureModal from './components/ArchitectureModal.jsx';
import Footer from './components/Footer.jsx';
import PublicSamplePanel from './components/PublicSamplePanel.jsx';
import {createViewLoader,resourcesForView} from './utils/viewResources';
import {
  addWorkspaceRule, createWorkspace, getUserStorageInfo,
  getWorkspaceDiscoveries, getWorkspaceDocuments, getWorkspaceEntities,
  getWorkspaceGraph, getWorkspaceHealth, getWorkspaceRules, getWorkspaceTimeline, listWorkspaces,
  queryKnowledgeStream, setAuthContext, uploadDocument
} from './api.js';

const VIEWS = [
  { id: 'query', label: 'Verify an answer', icon: Sparkles },
  { id: 'documents', label: 'Documents', icon: FileText },
  { id: 'health', label: 'Evidence health', icon: ShieldCheck },
  { id: 'graph', label: 'Knowledge map', icon: GitBranch },
  { id: 'rules', label: 'Verification rules', icon: Sliders }
];

const VIEW_PATHS = {
  query: '/',
  documents: '/documents',
  health: '/health',
  graph: '/map',
  rules: '/rules'
};

function viewFromLocation() {
  if (typeof window === 'undefined') return 'query';
  const entry = Object.entries(VIEW_PATHS).find(([, path]) => path === window.location.pathname);
  return entry?.[0] || 'query';
}

function AppContent({ isClerkConfigured = false, clerkUser = null, getToken = null, isAuthReady = true }) {
  const [workspaces, setWorkspaces] = useState([]);
  const [activeWorkspace, setActiveWorkspace] = useState(null);
  const [healthData, setHealthData] = useState(null);
  const [storageStats, setStorageStats] = useState(null);
  const [discoveries, setDiscoveries] = useState([]);
  const [entitiesData, setEntitiesData] = useState(null);
  const [timelineData, setTimelineData] = useState([]);
  const [graphData, setGraphData] = useState({ nodes: [], edges: [], stats: {} });
  const [graphLoading, setGraphLoading] = useState(false);
  const [graphError, setGraphError] = useState(false);
  const [graphFocusNodeId, setGraphFocusNodeId] = useState(null);
  const [pendingGraphClaim,setPendingGraphClaim]=useState(null);
  const [resourceStates,setResourceStates]=useState({});
  const loaderRef=useRef(null);
  if(!loaderRef.current)loaderRef.current=createViewLoader({documents:getWorkspaceDocuments,health:getWorkspaceHealth,discoveries:getWorkspaceDiscoveries,entities:getWorkspaceEntities,timeline:getWorkspaceTimeline,rules:getWorkspaceRules,graph:getWorkspaceGraph});
  const [rules, setRules] = useState([]);
  const [workspaceDocuments, setWorkspaceDocuments] = useState([]);
  const [activeView, setActiveView] = useState(viewFromLocation);
  const [isIngestOpen, setIsIngestOpen] = useState(false);
  const [isArchitectureOpen, setIsArchitectureOpen] = useState(false);
  const [isHealthy, setIsHealthy] = useState(null);
  const [isQuerying, setIsQuerying] = useState(false);
  const [pipelineStatus, setPipelineStatus] = useState(null);
  const [queryResult, setQueryResult] = useState(null);
  const [errorMessage, setErrorMessage] = useState(null);
  const [showSample,setShowSample] = useState(false);
  const canUsePrivate = !isClerkConfigured || Boolean(isAuthReady && clerkUser?.id);
  const ownerKey=isClerkConfigured ? clerkUser?.id : 'default_user';
  const [loadedOwner,setLoadedOwner]=useState(null);
  const [workspaceLoad,setWorkspaceLoad]=useState({owner:null,status:'idle'});
  const [workspaceLoadAttempt,setWorkspaceLoadAttempt]=useState(0);
  const restoreSelectionRef=useRef(null);
  const [workspaceNotice,setWorkspaceNotice]=useState(null);
  const currentWorkspaceLoad=workspaceLoad.owner===ownerKey ? workspaceLoad.status : 'loading';
  const isCurrentOwner=canUsePrivate && loadedOwner===ownerKey;
  const safeWorkspace=isCurrentOwner ? activeWorkspace : null;
  const scopeKey=safeWorkspace?.id ? JSON.stringify([ownerKey,safeWorkspace.id]) : null;
  const [loadedScope,setLoadedScope]=useState(null);
  const scopeReady=Boolean(scopeKey && loadedScope===scopeKey);
  const generation = useRef(0);
  const requestSequence=useRef(0);
  const requestRunning=useRef(false);
  const ownerRef=useRef(ownerKey || null);
  const activeIdRef=useRef(null);
  ownerRef.current=ownerKey||null;
  activeIdRef.current=activeWorkspace?.id||null;
  // A keyed owner session unmounts synchronously on identity/readiness change.
  // Fence any outstanding callback before the next session can reuse API context.
  useLayoutEffect(()=>{
    ownerRef.current=ownerKey||null;
    return ()=>{generation.current++;requestSequence.current++;requestRunning.current=false;ownerRef.current=null;activeIdRef.current=null;loaderRef.current.reset(null);setAuthContext(null,null);};
  },[]);

  useEffect(() => {
    const syncView = () => setActiveView(viewFromLocation());
    window.addEventListener('popstate', syncView);
    return () => window.removeEventListener('popstate', syncView);
  }, []);

  useEffect(() => {
    if (isClerkConfigured && !isAuthReady) return undefined;
    if (isClerkConfigured && !clerkUser?.id) {
      generation.current++;
      setAuthContext(null, null);
      setWorkspaceLoad({owner:null,status:'idle'});
      setQueryResult(null);
      setGraphData({nodes:[],edges:[],stats:{}});
      setHealthData(null);setRules([]);setTimelineData([]);setDiscoveries([]);setEntitiesData(null);
      setErrorMessage(null);setIsIngestOpen(false);setIsQuerying(false);setPipelineStatus(null);
      setWorkspaces([]);
      setActiveWorkspace(null);
      setWorkspaceDocuments([]);
      setStorageStats(null);
      return undefined;
    }

    setWorkspaceLoad({owner:ownerKey,status:'loading'});
    setIsHealthy(null);
    setLoadedOwner(null);setWorkspaces([]);setActiveWorkspace(null);
    setQueryResult(null);setWorkspaceDocuments([]);setHealthData(null);setGraphData({nodes:[],edges:[],stats:{}});
    setEntitiesData(null);setTimelineData([]);setRules([]);setDiscoveries([]);setStorageStats(null);
    let cancelled = false;
    const isCurrent = () => !cancelled;
    setAuthContext(clerkUser?.id || 'default_user', getToken);
    refreshStorageStats(isCurrent);
    loadWorkspaces(isCurrent);
    return () => { cancelled = true; };
  }, [clerkUser?.id, isClerkConfigured, isAuthReady, workspaceLoadAttempt]);

  const refreshStorageStats = async (isCurrent = () => true) => {
    const owner=ownerRef.current;
    try {
      const stats = await getUserStorageInfo();
      if (isCurrent() && owner===ownerRef.current) setStorageStats(stats);
    } catch (err) {
      console.error('Failed to load user storage stats:', err);
    }
  };

  const loadWorkspaces = async (isCurrent = () => true) => {
    try {
      const list = await listWorkspaces();
      if (!isCurrent()) return;
      if(!Array.isArray(list))throw new Error('Invalid workspace list');
      setWorkspaceLoad({owner:ownerKey,status:'ready'});
      setLoadedOwner(ownerKey);
      setWorkspaces(list);
      // An actual authenticated list success proves the backend is reachable;
      // it is not a claim that all dependencies are healthy.
      setIsHealthy(true);
      const restore=restoreSelectionRef.current;
      restoreSelectionRef.current=null;
      if(restore){
        const retained=list.find(item=>item.id===restore.id)||null;
        setActiveWorkspace(retained);
        if(restore.id&&!retained)setWorkspaceNotice('The previously selected workspace is no longer listed. It may have been lost after a temporary storage restart. No previous data was restored. Choose a current workspace, or re-add saved original sources.');
      }else setActiveWorkspace(list[0] || null);
    } catch (err) {
      console.error('Failed to load workspaces:', err);
      if (isCurrent()) {
        setWorkspaceLoad({owner:ownerKey,status:'error'});
      }
    }
  };

  useEffect(() => {
    generation.current++;requestSequence.current++;requestRunning.current=false;
    setLoadedScope(scopeKey);setIsIngestOpen(false);
    loaderRef.current.reset(null);setResourceStates({});setPendingGraphClaim(null);setGraphFocusNodeId(null);setGraphLoading(false);setGraphError(false);
    setQueryResult(null);setGraphData({nodes:[],edges:[],stats:{}});setWorkspaceDocuments([]);
    setHealthData(null);setRules([]);setTimelineData([]);setDiscoveries([]);setEntitiesData(null);
    setIsQuerying(false);setPipelineStatus(null);setErrorMessage(null);
  }, [activeWorkspace?.id, ownerKey]);

  useEffect(()=>{if(safeWorkspace?.id)void refreshWorkspaceData(safeWorkspace.id,activeView);},[safeWorkspace?.id,activeView,ownerKey]);

  const refreshWorkspaceData = async (workspaceId,view=activeView,force=false) => {
    if(!isCurrentOwner || workspaceId!==activeIdRef.current) return;
    const stamp=generation.current, owner=ownerRef.current;
    const current=()=>stamp===generation.current && owner===ownerRef.current && workspaceId===activeIdRef.current;
    const update=(resource,status,value)=>{
      if(!current())return;
      setResourceStates(previous=>({...previous,[resource]:status}));
      if(resource==='graph'){setGraphLoading(status==='loading');setGraphError(status==='error');}
      if(status!=='ready')return;
      if(resource==='documents')setWorkspaceDocuments(value||[]);
      if(resource==='health')setHealthData(value);
      if(resource==='discoveries')setDiscoveries(value?.discoveries||[]);
      if(resource==='entities')setEntitiesData(value);
      if(resource==='timeline')setTimelineData(value||[]);
      if(resource==='rules')setRules(value||[]);
      if(resource==='graph')setGraphData(value||{nodes:[],edges:[],stats:{}});
    };
    await loaderRef.current.load(view,{scope:JSON.stringify([owner,workspaceId,stamp]),workspaceId,current,onUpdate:update,force});
  };
  const invalidateWorkspaceView=(workspaceId)=>{
    if(workspaceId!==activeIdRef.current)return;
    generation.current++;requestSequence.current++;requestRunning.current=false;
    loaderRef.current.reset(null);setResourceStates({});setWorkspaceDocuments([]);setHealthData(null);setDiscoveries([]);setEntitiesData(null);setTimelineData([]);setRules([]);setGraphData({nodes:[],edges:[],stats:{}});setGraphLoading(false);setGraphError(false);setQueryResult(null);setGraphFocusNodeId(null);setPendingGraphClaim(null);setIsQuerying(false);setPipelineStatus(null);
    void refreshWorkspaceData(workspaceId,activeView,true);
    if(activeView!=='query'&&activeView!=='documents')void refreshWorkspaceData(workspaceId,'documents',true);
    void refreshStorageStats();
  };

  const selectWorkspace=(workspace)=>{
    if(workspace?.id===activeIdRef.current)return;
    generation.current++;requestSequence.current++;requestRunning.current=false;
    setLoadedScope(null);setQueryResult(null);setIsIngestOpen(false);setIsQuerying(false);setPipelineStatus(null);setErrorMessage(null);
    setActiveWorkspace(workspace);
  };
  const refreshWorkspaceList=()=>{
    if(!isCurrentOwner||ownerRef.current!==ownerKey)return;
    // Explicitly recheck account inventory, not stale workspace endpoints.
    // The server's existing list initialization may create a new empty default;
    // never mistake it for a recovered record or select it silently.
    restoreSelectionRef.current={id:activeIdRef.current};
    generation.current++;requestSequence.current++;requestRunning.current=false;
    setLoadedOwner(null);setLoadedScope(null);setQueryResult(null);setIsIngestOpen(false);setIsQuerying(false);setPipelineStatus(null);
    setWorkspaceNotice(null);setWorkspaceLoad({owner:ownerKey,status:'loading'});
    setWorkspaceLoadAttempt(v=>v+1);
  };
  const retryWorkspaceList=()=>{
    if(!canUsePrivate || currentWorkspaceLoad!=='error')return;
    setWorkspaceLoad({owner:ownerKey,status:'loading'});
    setWorkspaceLoadAttempt(v=>v+1);
  };
  const handleCreateWorkspace = async (name, description) => {
    if(!isCurrentOwner||ownerRef.current!==ownerKey)return false;
    const owner=ownerRef.current,stamp=generation.current;
    const current=()=>owner===ownerRef.current&&stamp===generation.current;
    try {
      const workspace = await createWorkspace(name, description, current);
      if(!current())return false;
      if(!workspace?.id)throw new Error('Invalid workspace response');
      setWorkspaces((current) => [...current, workspace]);
      selectWorkspace(workspace);
      refreshStorageStats();
      return true;
    } catch (err) {
      console.error('Failed to create workspace:', err);
      return false;
    }
  };

  const handleIngestDocument = async (document) => {
    if (!safeWorkspace?.id || ownerRef.current!==ownerKey || safeWorkspace.id!==activeIdRef.current) return;
    const workspaceId=safeWorkspace.id,owner=ownerRef.current,stamp=generation.current;
    const current=()=>owner===ownerRef.current&&stamp===generation.current&&workspaceId===activeIdRef.current;
    setErrorMessage(null);
    try {
      const result = await uploadDocument(workspaceId, document, current);
      if(current())invalidateWorkspaceView(workspaceId);
      return result;
    } catch (err) {
      if(current())setErrorMessage('Document ingestion failed. Check the source and service, then retry.');
      throw err;
    }
  };

  const handleAddRule = async (rule) => {
    if (!safeWorkspace?.id || ownerRef.current!==ownerKey || safeWorkspace.id!==activeIdRef.current) return;
    const workspaceId=safeWorkspace.id,owner=ownerRef.current,stamp=generation.current;
    const current=()=>owner===ownerRef.current&&stamp===generation.current&&workspaceId===activeIdRef.current;
    const result = await addWorkspaceRule(workspaceId, rule, current);
    if(current())invalidateWorkspaceView(workspaceId);
    return result;
  };

  const navigateView = (view) => {
    if (!VIEW_PATHS[view]) return;
    if (window.location.pathname !== VIEW_PATHS[view]) {
      window.history.pushState({}, '', VIEW_PATHS[view]);
    }
    setActiveView(view);
    window.scrollTo({ top: 0, behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth' });
  };

  const handleRunQuery = async (queryText) => {
    if (!scopeReady || requestRunning.current || !canUsePrivate || ownerRef.current!==ownerKey || activeWorkspace?.id!==activeIdRef.current) return;
    const workspaceId=activeWorkspace.id, stamp=generation.current, owner=ownerRef.current, requestId=++requestSequence.current;
    const current=()=>requestId===requestSequence.current&&stamp===generation.current&&owner===ownerRef.current&&workspaceId===activeIdRef.current;
    requestRunning.current=true;setErrorMessage(null);setQueryResult(null);
    setIsQuerying(true);
    setPipelineStatus('Preparing the verification path.');
    try {
      const result = await queryKnowledgeStream(
        activeWorkspace.id,
        queryText,
        message=>{if(current())setPipelineStatus(message);},
        current
      );
      if(!current())return;
      setQueryResult(result);
    } catch (err) {
      console.error('Knowledge query failed:', err);
      if(current())setErrorMessage(err.message || 'Evidence review failed.');
    } finally {
      if(current()){requestRunning.current=false;setIsQuerying(false);setPipelineStatus(null);}
    }
  };

  const handleAskGraphNode = (node) => {
    if (!node?.label) return;
    // Show streaming progress immediately; waiting for the final answer made
    // the graph action appear unresponsive on longer verification runs.
    navigateView('query');
    handleRunQuery(`What does the workspace evidence establish about "${node.label}"? Cite supporting or contradictory passages and identify any uncertainty.`);
  };

  const handleFocusGraphClaim = (claim) => {
    const label = claim?.claim_text || claim?.statement || claim?.claim;
    if(!label)return;
    setPendingGraphClaim(label);
    navigateView('graph');
  };
  useEffect(()=>{
    if(!scopeReady||!pendingGraphClaim||activeView!=='graph'||resourceStates.graph!=='ready')return;
    const norm=text=>String(text||'').trim().toLowerCase().replace(/\s+/g,' ');
    const matches=graphData.nodes.filter(node=>node.type==='CLAIM'&&norm(node.label)===norm(pendingGraphClaim));
    if(matches.length===1)setGraphFocusNodeId(matches[0].id);
    else setErrorMessage('No unique matching claim in the loaded graph. Check the evidence directly or inspect the map manually.');
    setPendingGraphClaim(null);
  },[scopeReady,pendingGraphClaim,activeView,resourceStates.graph,graphData]);
  const docCount=scopeReady&&resourceStates.documents==='ready'?workspaceDocuments.length:null;
  const visibleResources=resourcesForView(activeView);
  const viewPending=visibleResources.some(name=>!resourceStates[name]||resourceStates[name]==='loading');
  const viewFailed=visibleResources.some(name=>resourceStates[name]==='error');
  const viewReady=scopeReady&&!viewPending&&!viewFailed;
  const visibleQuery=scopeReady?queryResult:null;

  return (
    <div className="app-shell flex flex-col bg-trust-bg selection:bg-trust-accent/30 selection:text-white">
      <KnowledgeHeader
        key={isClerkConfigured ? (ownerKey||'signed-out') : 'local-owner'}
        workspaces={isCurrentOwner ? workspaces : []}
        activeWorkspace={safeWorkspace}
        onSelectWorkspace={selectWorkspace}
        onCreateWorkspace={handleCreateWorkspace}
        canUsePrivate={canUsePrivate}
        canSelectWorkspace={isCurrentOwner}
        onOpenIngest={() => {if(safeWorkspace)setIsIngestOpen(true);}}
        healthData={scopeReady ? healthData : null}
        storageStats={isCurrentOwner ? storageStats : null}
        isHealthy={isHealthy}
        isClerkConfigured={isClerkConfigured}
        onRefresh={() => {
          if(canUsePrivate&&currentWorkspaceLoad==='error')retryWorkspaceList();
          else refreshWorkspaceList();
        }}
        activeView={activeView}
        onNavigate={navigateView}
      />

      <main className="flex-1 pb-14">
        <div className="tl-shell">
          {activeView === 'query' && !safeWorkspace && (
            <section className="tl-hero">
              <div className="tl-hero-copy">
                <div className="editorial-kicker flex items-center gap-2 tl-status"><ShieldCheck className="h-3.5 w-3.5" />Private evidence workspace</div>
                <h1 className="tl-hero-title">Answers you can <em>trace</em> to the record.</h1>
                <p className="tl-hero-description">Bring in your working documents, ask a precise question, and review the evidence that supports—or limits—the answer.</p>
                <div className="mt-7 flex flex-wrap gap-3">
                  <button disabled={!safeWorkspace} data-guide-id="add-source" onClick={() => setIsIngestOpen(true)} className="tl-primary inline-flex items-center gap-2 px-4 py-2.5 text-xs font-bold">Add source material <ArrowUpRight className="h-4 w-4" /></button>
                  <button onClick={()=>setShowSample(v=>!v)} className="tl-secondary inline-flex items-center gap-2 px-4 py-2.5 text-xs font-bold" aria-expanded={showSample}>Try a synthetic sample <ArrowUpRight className="h-4 w-4"/></button>
                  <button onClick={() => setIsArchitectureOpen(true)} className="tl-secondary inline-flex items-center gap-2 px-4 py-2.5 text-xs font-bold">How it works <Compass className="h-4 w-4 tl-status" /></button>
                </div>
              </div>
              <div className="tl-assurance text-xs">
                <div><p className="editorial-kicker tl-status">01 · private</p><p className="mt-2 font-semibold">One workspace, one evidence record.</p></div>
                <div><p className="editorial-kicker tl-status">02 · linked</p><p className="mt-2 font-semibold">Claims stay beside their source passages.</p></div>
                <div><p className="editorial-kicker tl-status">03 · candid</p><p className="mt-2 font-semibold">Uncertainty is part of the answer.</p></div>
              </div>
            </section>
          )}

          {activeView==='query'&&safeWorkspace&&<button onClick={()=>setShowSample(v=>!v)} aria-expanded={showSample} className="tl-secondary mt-4 px-3 py-2 text-xs">Try a synthetic sample</button>}
          {activeView==='query' && showSample && <PublicSamplePanel/>}
          {activeView==='query'&&!canUsePrivate && <div className="mt-5 rounded-xl border border-[var(--tl-line-300)] p-4 text-sm" role="status">Sign in to access or create a private workspace. The synthetic sample above needs no account.</div>}
          {isCurrentOwner&&workspaceNotice&&<div role="alert" className="mt-5 rounded-xl border border-[var(--tl-line-300)] p-4 text-sm">{workspaceNotice}</div>}
          {isCurrentOwner && errorMessage && <div className="mt-5 flex items-start gap-3 rounded-[18px] border border-trust-red/25 bg-trust-red-bg px-4 py-3 text-xs text-[#7c302b]"><AlertCircle className="mt-0.5 h-4 w-4 shrink-0" /><div><span className="font-bold">Action needed.</span> {errorMessage}</div></div>}

          <section key={activeView} className="tl-page">
            <div className="tl-workspace-bar">
              <div>
                <div className="editorial-kicker tl-status">{activeView === 'query' ? 'Evidence Resolution Desk' : 'Workspace'}</div>
                <h2 className="mt-2 text-2xl font-semibold tracking-[-.055em] text-[#28251f]">{activeView === 'query' ? safeWorkspace?.name || (canUsePrivate ? 'Choose or create a workspace' : 'Sign in for private workspaces') : VIEWS.find((view) => view.id === activeView)?.label}</h2>
                <p className="mt-1 text-xs text-trust-muted">{activeView === 'query' ? 'Ask the record and inspect the result without leaving the evidence.' : safeWorkspace?.name || 'Your evidence workspace'}</p>
              </div>
              <div className="flex flex-wrap gap-2 text-[10px] font-mono">
                <span className="tl-pill inline-flex items-center gap-1.5 px-3 py-1.5"><FileText className="h-3 w-3 tl-status" />{isCurrentOwner&&docCount!==null?docCount+' sources':'Sources not loaded'}</span>
                <span className="tl-pill inline-flex items-center gap-1.5 px-3 py-1.5"><HardDrive className="h-3 w-3 tl-status" />{isCurrentOwner&&storageStats?.durable===true ? 'durable' : isCurrentOwner&&storageStats?.durable===false?'temporary': 'unconfirmed'} storage</span>
              </div>
            </div>
            {isCurrentOwner&&storageStats?.durable===false&&<p role="status" className="mt-2 mb-3 text-xs text-trust-muted">Temporary workspace storage may be lost when the backend restarts. Keep source copies and download review receipts before a restart.</p>}
            <nav aria-label="Workspace pages" className="tl-tab-row border-y border-[var(--tl-line-300)]">
              {VIEWS.slice(0,2).map(({id,label,icon:Icon})=><button key={id} data-guide-id={`nav-${id}`} aria-current={activeView===id?'page':undefined} onClick={()=>navigateView(id)} className={`tl-tab ${activeView===id?'is-active':''}`}><Icon className="h-3.5 w-3.5"/>{label}{id==='documents'&&isCurrentOwner&&docCount!==null?` (${docCount})`:''}</button>)}
              <details open={['health','graph','rules'].includes(activeView)?true:undefined} className="p-2 text-xs"><summary className="cursor-pointer font-semibold">Technical review</summary><div className="mt-2 flex flex-wrap gap-2">{VIEWS.slice(2).map(({id,label,icon:Icon})=><button key={id} data-guide-id={`nav-${id}`} aria-current={activeView===id?'page':undefined} onClick={()=>navigateView(id)} className={`tl-tab ${activeView===id?'is-active':''}`}><Icon className="h-3.5 w-3.5"/>{label}</button>)}<button onClick={()=>setIsArchitectureOpen(true)} className="tl-tab">Architecture</button></div></details>
            </nav>
            <div className="mt-4 tl-panel overflow-hidden">
              {!isCurrentOwner && canUsePrivate && currentWorkspaceLoad==='error' && <div role="alert" className="p-5 text-sm text-[#6d665d]">The current account's workspaces could not be loaded. <button type="button" className="tl-secondary px-3 py-2" onClick={retryWorkspaceList}>Retry workspaces</button></div>}
              {!isCurrentOwner && canUsePrivate && currentWorkspaceLoad!=='error' && <p role="status" className="p-5 text-sm text-[#6d665d]">Loading private workspaces for the current account…</p>}
              {!isCurrentOwner && !canUsePrivate && <p className="p-5 text-sm text-[#6d665d]">Private evidence is available after signing in.</p>}
              {isCurrentOwner&&!safeWorkspace&&<p className="p-5 text-sm text-[#6d665d]">Choose or create a workspace using the workspace selector before opening private evidence.</p>}
              {isCurrentOwner&&safeWorkspace&&(!scopeReady||viewPending)&&<p role="status" className="p-4 text-sm text-trust-muted">Loading the requested evidence view…</p>}
              {isCurrentOwner&&safeWorkspace&&scopeReady&&viewFailed&&<div role="status" className="p-4 text-sm">Some requested evidence could not be loaded. No empty result has been assumed. <button className="tl-secondary px-3 py-2" onClick={refreshWorkspaceList}>Check workspaces and retry</button></div>}
              {isCurrentOwner && activeView === 'query' && <><QueryConsole key={scopeKey||"no-workspace"} onRunQuery={handleRunQuery} isLoading={scopeReady&&isQuerying} progressMessage={scopeReady?pipelineStatus:null} activeWorkspace={scopeReady?safeWorkspace:null} /><AnswerContractPanel data={visibleQuery} onFocusGraph={handleFocusGraphClaim} />{visibleQuery?.plan_trace?.length>0&&<details className="p-4"><summary className="text-sm font-semibold">Execution details</summary><SpecialistCanvas isExecuting={false} activePlanTrace={visibleQuery.plan_trace} intent={visibleQuery.intent} latencyMs={visibleQuery.latency_ms}/></details>}</>}
              {isCurrentOwner && viewReady && activeView === 'documents' && <DocumentLibrary documents={workspaceDocuments} activeWorkspace={activeWorkspace} />}
              {isCurrentOwner && viewReady && activeView === 'health' && <HealthAuditDashboard healthData={healthData} discoveries={discoveries} activeWorkspace={activeWorkspace} />}
              {isCurrentOwner && viewReady && activeView === 'graph' && <KnowledgeMap workspace={activeWorkspace} graph={graphData} graphLoading={graphLoading} graphError={graphError} timelineData={timelineData} entitiesData={entitiesData} focusNodeId={graphFocusNodeId} onFocusHandled={() => setGraphFocusNodeId(null)} onAskNode={handleAskGraphNode} />}
              {isCurrentOwner && viewReady && activeView === 'rules' && <SemanticRulesManager key={scopeKey} rules={rules} onAddRule={handleAddRule} activeWorkspace={activeWorkspace} />}
            </div>
          </section>
        </div>
      </main>

      <IngestionModal key={scopeKey||"no-workspace"} isOpen={scopeReady&&isIngestOpen} onClose={() => setIsIngestOpen(false)} onIngest={handleIngestDocument} activeWorkspace={safeWorkspace} />
      <ArchitectureModal isOpen={isArchitectureOpen} onClose={() => setIsArchitectureOpen(false)} />
      <Footer />

    </div>
  );
}

function ClerkAppWrapper() {
  const { user, isLoaded } = useUser();
  const { getToken } = useAuth();
  const ownerSessionKey=JSON.stringify([Boolean(isLoaded),isLoaded ? user?.id||null : null]);
  return <AppContent key={ownerSessionKey} isClerkConfigured clerkUser={user} getToken={getToken} isAuthReady={isLoaded} />;
}

function StandaloneAppWrapper() {
  return <AppContent />;
}

export default function App({ isClerkConfigured = false }) {
  return isClerkConfigured ? <ClerkAppWrapper /> : <StandaloneAppWrapper />;
}
