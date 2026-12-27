import React, { useEffect, useState, useRef } from 'react';
import { useAuth, useUser } from '@clerk/clerk-react';
import {
  Activity, AlertCircle, ArrowUpRight, Compass, FileText, GitBranch,
  HardDrive, Layers, ShieldCheck, Sliders, Sparkles
} from 'lucide-react';
import KnowledgeHeader from './components/KnowledgeHeader.jsx';
import QueryConsole from './components/QueryConsole.jsx';
import ImpactDesk from './impact/ImpactDesk.jsx';
import InvoiceDesk from './invoices/InvoiceDesk.jsx';
import ResearchDesk from './research/ResearchDesk.jsx';
import SpecialistCanvas from './components/SpecialistCanvas.jsx';
import AnswerContractPanel from './components/AnswerContractPanel.jsx';
import HealthAuditDashboard from './components/HealthAuditDashboard.jsx';
import KnowledgeGraphTimeline from './components/KnowledgeGraphTimeline.jsx';
import KnowledgeMap from './components/KnowledgeMap.jsx';
import DocumentLibrary from './components/DocumentLibrary.jsx';
import PrivateEvidenceRequests from './components/PrivateEvidenceRequests.jsx';
import DecisionRegister from './components/DecisionRegister.jsx';
import SemanticRulesManager from './components/SemanticRulesManager.jsx';
import IngestionModal from './components/IngestionModal.jsx';
import ArchitectureModal from './components/ArchitectureModal.jsx';
import Footer from './components/Footer.jsx';
import PublicSamplePanel from './components/PublicSamplePanel.jsx';
import GuideChat from './components/guide/GuideChat.jsx';
import {
  addWorkspaceRule, checkHealth, createWorkspace, getUserStorageInfo,
  getWorkspaceDiscoveries, getWorkspaceDocuments, getWorkspaceEntities,
  getWorkspaceGraph, getWorkspaceHealth, getWorkspaceRules, getWorkspaceTimeline, listWorkspaces,
  queryKnowledgeStream, setAuthContext, uploadDocument
} from './api.js';

const COMPACT_VIEW_LABELS = { research:'Investigate', invoices:'Invoices', impact: 'Impact', query: 'Review', documents: 'Sources', health: 'Health', graph: 'Map', rules: 'Rules' };

const VIEWS = [
  { id: 'research', label: 'Investigations', icon: Compass },
  { id: 'invoices', label: 'Invoice exceptions', icon: FileText },
  { id: 'impact', label: 'Policy impact', icon: GitBranch },
  { id: 'query', label: 'Verify an answer', icon: Sparkles },
  { id: 'documents', label: 'Documents', icon: FileText },
  { id: 'health', label: 'Evidence health', icon: ShieldCheck },
  { id: 'graph', label: 'Knowledge map', icon: GitBranch },
  { id: 'rules', label: 'Verification rules', icon: Sliders }
];

const VIEW_PATHS = {
  research: '/',
  invoices: '/invoices',
  impact: '/impact',
  query: '/ask',
  documents: '/documents',
  health: '/health',
  graph: '/map',
  rules: '/rules'
};

function viewFromLocation() {
  if (typeof window === 'undefined') return 'research';
  if(window.location.pathname==='/impact') return 'impact';
  const entry = Object.entries(VIEW_PATHS).find(([, path]) => path === window.location.pathname);
  return entry?.[0] || 'research';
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
  const isCurrentOwner=canUsePrivate && loadedOwner===ownerKey;
  const safeWorkspace=isCurrentOwner ? activeWorkspace : null;
  const generation = useRef(0);
  const ownerRef=useRef(clerkUser?.id || null);
  const activeIdRef=useRef(null);
  ownerRef.current=clerkUser?.id||null;
  activeIdRef.current=activeWorkspace?.id||null;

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

    setLoadedOwner(null);setWorkspaces([]);setActiveWorkspace(null);
    setQueryResult(null);setWorkspaceDocuments([]);setHealthData(null);setGraphData({nodes:[],edges:[],stats:{}});
    setEntitiesData(null);setTimelineData([]);setRules([]);setDiscoveries([]);setStorageStats(null);
    let cancelled = false;
    const isCurrent = () => !cancelled;
    setAuthContext(clerkUser?.id || 'default_user', getToken);
    checkHealth().then((ok) => isCurrent() && setIsHealthy(ok));
    refreshStorageStats(isCurrent);
    loadWorkspaces(isCurrent);
    return () => { cancelled = true; };
  }, [clerkUser?.id, isClerkConfigured, isAuthReady]);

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
      setLoadedOwner(ownerKey);
      setWorkspaces(list);
      setActiveWorkspace(list[0] || null);
    } catch (err) {
      console.error('Failed to load workspaces:', err);
      if (isCurrent()) {
        setErrorMessage(`Unable to connect to the TrustLens backend. The production server may be starting; please retry in a moment. (${err.message})`);
      }
    }
  };

  useEffect(() => {
    generation.current++;
    setQueryResult(null);setGraphData({nodes:[],edges:[],stats:{}});setWorkspaceDocuments([]);
    setHealthData(null);setRules([]);setTimelineData([]);setDiscoveries([]);setEntitiesData(null);
    setIsQuerying(false);setPipelineStatus(null);setErrorMessage(null);
    if (activeWorkspace?.id && canUsePrivate) refreshWorkspaceData(activeWorkspace.id);
  }, [activeWorkspace?.id]);

  const refreshWorkspaceData = async (workspaceId) => {
    if(!canUsePrivate || workspaceId!==activeIdRef.current) return;
    const stamp=generation.current, owner=ownerRef.current;
    const current=()=>stamp===generation.current && owner===ownerRef.current && workspaceId===activeIdRef.current;
    try {
      setGraphLoading(true);
      const [health, discoveryResult, entities, timeline, workspaceRules, documents, graph] = await Promise.all([
        getWorkspaceHealth(workspaceId).catch(() => null),
        getWorkspaceDiscoveries(workspaceId).catch(() => ({ discoveries: [] })),
        getWorkspaceEntities(workspaceId).catch(() => null),
        getWorkspaceTimeline(workspaceId).catch(() => []),
        getWorkspaceRules(workspaceId).catch(() => []),
        getWorkspaceDocuments(workspaceId).catch(() => []),
        getWorkspaceGraph(workspaceId).catch(() => null)
      ]);
      if(!current())return;
      setHealthData(health);
      setDiscoveries(discoveryResult?.discoveries || []);
      setEntitiesData(entities);
      setTimelineData(timeline || []);
      setRules(workspaceRules || []);
      setWorkspaceDocuments(documents || []);
      setGraphData(graph || { nodes: [], edges: [], stats: {} });
      setGraphError(!graph);
      refreshStorageStats();
    } catch (err) {
      console.error('Error refreshing workspace data:', err);
      if(current())setGraphError(true);
    } finally {
      if(current())setGraphLoading(false);
    }
  };

  const handleCreateWorkspace = async (name, description) => {
    if(!canUsePrivate)return;
    try {
      const owner=ownerRef.current;
      const workspace = await createWorkspace(name, description);
      if(owner!==ownerRef.current)return;
      setWorkspaces((current) => [...current, workspace]);
      setActiveWorkspace(workspace);
      refreshStorageStats();
    } catch (err) {
      console.error('Failed to create workspace:', err);
      setErrorMessage(`Could not create the workspace: ${err.message}`);
    }
  };

  const handleIngestDocument = async (document) => {
    if (!safeWorkspace?.id) return;
    setErrorMessage(null);
    try {
      const result = await uploadDocument(activeWorkspace.id, document);
      await refreshWorkspaceData(activeWorkspace.id);
      return result;
    } catch (err) {
      console.error('Ingestion failed:', err);
      const hint = /failed to fetch|networkerror/i.test(err.message) ? ' The backend may be waking up; retry shortly.' : '';
      setErrorMessage(`Document ingestion failed: ${err.message}.${hint}`);
      throw err;
    }
  };

  const handleAddRule = async (rule) => {
    if (!safeWorkspace?.id) return;
    const result = await addWorkspaceRule(activeWorkspace.id, rule);
    await refreshWorkspaceData(activeWorkspace.id);
    return result;
  };

  const navigateView = (view) => {
    if (!VIEW_PATHS[view]) return;
    if (window.location.pathname !== VIEW_PATHS[view]) {
      window.history.pushState({}, '', VIEW_PATHS[view]);
    }
    setActiveView(view);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleRunQuery = async (queryText) => {
    if (!safeWorkspace?.id || isQuerying || !canUsePrivate) return;
    const workspaceId=activeWorkspace.id, stamp=generation.current, owner=ownerRef.current;
    const current=()=>stamp===generation.current&&owner===ownerRef.current&&workspaceId===activeIdRef.current;
    setErrorMessage(null);
    setIsQuerying(true);
    setPipelineStatus('Preparing the verification path.');
    try {
      const result = await queryKnowledgeStream(
        activeWorkspace.id,
        queryText,
        message=>{if(current())setPipelineStatus(message);}
      );
      if(!current())return;
      setQueryResult(result);
      if (window.location.pathname !== VIEW_PATHS.query) navigateView('query');
    } catch (err) {
      console.error('Knowledge query failed:', err);
      if(current())setErrorMessage(err.message || 'Evidence review failed.');
    } finally {
      if(current()){setIsQuerying(false);setPipelineStatus(null);}
    }
  };

  useEffect(() => {
    if (!queryResult || window.location.pathname !== VIEW_PATHS.query) return undefined;
    const frame = window.requestAnimationFrame(() => {
      const resultHeading = document.querySelector('#private-evidence-result h3');
      if (!resultHeading) return;
      resultHeading.focus({ preventScroll: true });
      resultHeading.scrollIntoView({ block: 'start', behavior: 'auto' });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [queryResult]);

  const handleAskGraphNode = (node) => {
    if (!node?.label) return;
    // Show streaming progress immediately; waiting for the final answer made
    // the graph action appear unresponsive on longer verification runs.
    navigateView('query');
    handleRunQuery(`What does the workspace evidence establish about "${node.label}"? Cite supporting or contradictory passages and identify any uncertainty.`);
  };

  const handleFocusGraphClaim = (claim) => {
    const label = claim?.claim_text || claim?.statement || claim?.claim;
    const normalized = (label || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim();
    const match = graphData.nodes.find((node) => node.type === 'CLAIM' && ((node.label || '').toLowerCase() === (label || '').toLowerCase() || (node.label || '').toLowerCase().includes(normalized)));
    if (match) {
      setGraphFocusNodeId(match.id);
      navigateView('graph');
    }
  };

  const handleGuideAction = (action) => {
    if (action === 'openIngest' && safeWorkspace) setIsIngestOpen(true);
    if (action === 'navigateQuery') navigateView('query');
    if (action === 'navigateDocuments') navigateView('documents');
    if (action === 'navigateGraph') navigateView('graph');
    if (action === 'navigateHealth') navigateView('health');
  };

  return (
    <div className={`app-shell flex flex-col bg-trust-bg selection:bg-trust-accent/30 selection:text-white ${activeView==='invoices'?'invoice-shell':activeView==='research'?'research-shell':''}`}>
      <KnowledgeHeader
        workspaces={isCurrentOwner ? workspaces : []}
        activeWorkspace={safeWorkspace}
        onSelectWorkspace={setActiveWorkspace}
        onCreateWorkspace={handleCreateWorkspace}
        canUsePrivate={canUsePrivate}
        onOpenIngest={() => {if(safeWorkspace)setIsIngestOpen(true);}}
        healthData={isCurrentOwner ? healthData : null}
        storageStats={isCurrentOwner ? storageStats : null}
        isHealthy={isHealthy}
        isClerkConfigured={isClerkConfigured}
        onRefresh={() => {
          if (activeWorkspace) refreshWorkspaceData(activeWorkspace.id);
          refreshStorageStats();
        }}
        activeView={activeView}
        onNavigate={navigateView}
      />

      <main className="flex-1 pb-14">
        <div className="tl-shell">
          {['research','impact','invoices'].includes(activeView) ? <>
            <nav aria-label="Workspace pages" className="tl-tab-row border-b border-[var(--tl-line-300)]">{VIEWS.filter(v=>v.id!=='invoices'||activeView==='invoices').filter(v=>activeView!=='research'||['research','query','documents','graph','impact'].includes(v.id)).map(({id,label,icon:Icon})=><button key={id} data-guide-id={`nav-${id}`} onClick={()=>navigateView(id)} aria-current={activeView===id?'page':undefined} aria-label={label} className={`tl-tab ${activeView===id?'is-active':''}`}><Icon aria-hidden="true" className="h-3.5 w-3.5"/><span className="tl-nav-long">{label}</span><span aria-hidden="true" className="tl-nav-compact">{COMPACT_VIEW_LABELS[id]}</span></button>)}</nav>
            {activeView==='research'?<ResearchDesk onPrivateWorkspace={()=>navigateView('query')}/>:activeView==='invoices'?<InvoiceDesk/>:<ImpactDesk />}
          </> : <>
          <div className="tl-desk-context">
            <div className="tl-desk-context-main"><span className="tl-desk-path">Workspace / {safeWorkspace?.name || 'Evidence desk'}</span>
              <h1>{activeView === 'query' ? 'Evidence review' : VIEWS.find(view => view.id === activeView)?.label}</h1>
              <p>{activeView === 'query' ? 'Ask a question, compare source reports and inspect the original passages.' : safeWorkspace?.name || 'Your evidence workspace'}</p>
            </div>
            <div className="tl-desk-context-actions">
              {activeView === 'query' && <button type="button" onClick={()=>setShowSample(v=>!v)} className="tl-secondary" aria-expanded={showSample}>Synthetic sample <ArrowUpRight aria-hidden="true" size={15}/></button>}
              <button type="button" onClick={() => setIsArchitectureOpen(true)} className="tl-secondary">How it works <Compass aria-hidden="true" size={15}/></button>
            </div>
          </div>
          {activeView==='query' && showSample && <PublicSamplePanel/>}
          {activeView==='query'&&!canUsePrivate && <div className="tl-desk-empty" role="status"><ShieldCheck aria-hidden="true"/><div><strong>Sign in to review your own sources</strong><p>The synthetic sample needs no account.</p></div><button type="button" className="tl-secondary" onClick={()=>setShowSample(v=>!v)} aria-expanded={showSample}>{showSample?'Hide sample':'Open sample'}</button></div>}
          {errorMessage && <div className="mt-5 flex items-start gap-3 rounded-[18px] border border-trust-red/25 bg-trust-red-bg px-4 py-3 text-xs text-[#7c302b]"><AlertCircle className="mt-0.5 h-4 w-4 shrink-0" /><div><span className="font-bold">Action needed.</span> {errorMessage}</div></div>}

          <section key={activeView} className="tl-page">
            <div className="tl-workspace-bar" aria-label="Workspace status">
              <span>{safeWorkspace?.name || 'No active workspace'}</span>
              <div className="tl-desk-status"><span><FileText aria-hidden="true" size={15}/>{isCurrentOwner ? workspaceDocuments.length + ' sources' : 'Sources unavailable'}</span><span><HardDrive aria-hidden="true" size={15}/>{isCurrentOwner && storageStats ? storageStats.durable ? 'Durable storage' : 'Temporary storage' : 'Storage not checked'}</span></div>
            </div>
            <nav aria-label="Workspace pages" className="tl-tab-row border-y border-[var(--tl-line-300)]">
              {VIEWS.filter(v=>v.id!=='invoices').map(({ id, label, icon: Icon }) => <button key={id} data-guide-id={`nav-${id}`} onClick={() => navigateView(id)} aria-current={activeView === id ? 'page' : undefined} aria-label={label} className={`tl-tab ${activeView === id ? 'is-active' : ''}`}><Icon aria-hidden="true" className="h-3.5 w-3.5" /><span className="tl-nav-long">{label}</span><span aria-hidden="true" className="tl-nav-compact">{COMPACT_VIEW_LABELS[id]}</span>{id === 'documents' ? ` (${isCurrentOwner ? workspaceDocuments.length : 0})` : ''}</button>)}
            </nav>
            <div className="mt-4 tl-panel overflow-hidden">
              {!isCurrentOwner && <p className="p-5 text-sm text-[#6d665d]" role="status">{canUsePrivate ? 'Loading the current account’s evidence.' : 'Private review requires sign-in.'}</p>}
              {isCurrentOwner && activeView === 'query' && <><QueryConsole onRunQuery={handleRunQuery} isLoading={isQuerying} progressMessage={pipelineStatus} activeWorkspace={activeWorkspace} />{queryResult && <div id="private-evidence-result"><AnswerContractPanel data={queryResult} onFocusGraph={handleFocusGraphClaim} /></div>}{(isQuerying || queryResult) && <details className="tl-execution-record"><summary>Verification path and routing details</summary><SpecialistCanvas isExecuting={isQuerying} activePlanTrace={queryResult?.plan_trace || []} intent={queryResult?.intent} latencyMs={queryResult?.latency_ms} /></details>}</>}
              {isCurrentOwner && activeView === 'documents' && <><DocumentLibrary documents={workspaceDocuments} activeWorkspace={activeWorkspace} />{activeWorkspace?.id && <PrivateEvidenceRequests key={ownerKey+':'+activeWorkspace.id} workspace={activeWorkspace} documents={workspaceDocuments} ownerKey={ownerKey}/>} {activeWorkspace?.id && <DecisionRegister key={'decisions:'+ownerKey+':'+activeWorkspace.id} workspace={activeWorkspace} ownerKey={ownerKey}/>}</>}
              {isCurrentOwner && activeView === 'health' && <HealthAuditDashboard healthData={healthData} discoveries={discoveries} activeWorkspace={activeWorkspace} />}
              {isCurrentOwner && activeView === 'graph' && <KnowledgeMap workspace={activeWorkspace} graph={graphData} graphLoading={graphLoading} graphError={graphError} timelineData={timelineData} entitiesData={entitiesData} focusNodeId={graphFocusNodeId} onFocusHandled={() => setGraphFocusNodeId(null)} onAskNode={handleAskGraphNode} />}
              {isCurrentOwner && activeView === 'rules' && <SemanticRulesManager rules={rules} onAddRule={handleAddRule} activeWorkspace={activeWorkspace} />}
            </div>
          </section>
          </>}
        </div>
      </main>

      <IngestionModal isOpen={isIngestOpen} onClose={() => setIsIngestOpen(false)} onIngest={handleIngestDocument} activeWorkspace={safeWorkspace} storageStats={isCurrentOwner ? storageStats : null} />
      <ArchitectureModal isOpen={isArchitectureOpen} onClose={() => setIsArchitectureOpen(false)} />
      <Footer />
      {!['research','impact','invoices'].includes(activeView)&&<GuideChat context={{ view: activeView, documents: isCurrentOwner ? workspaceDocuments.length : 0, hasGraph: isCurrentOwner && graphData.nodes.length > 0 }} onAction={handleGuideAction} />}
    </div>
  );
}

function ClerkAppWrapper() {
  const { user, isLoaded } = useUser();
  const { getToken } = useAuth();
  return <AppContent isClerkConfigured clerkUser={user} getToken={getToken} isAuthReady={isLoaded} />;
}

function StandaloneAppWrapper() {
  return <AppContent />;
}

export default function App({ isClerkConfigured = false }) {
  return isClerkConfigured ? <ClerkAppWrapper /> : <StandaloneAppWrapper />;
}
