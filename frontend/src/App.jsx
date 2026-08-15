import { useCallback, useEffect, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import {
  ArrowDownToLine, ArrowRight, ArrowUpRight, AudioLines, BookOpen, ChevronRight,
  Compass, FileText, Layers3, LoaderCircle, MessageSquare, Pause, Pencil, Play, Plus,
  RefreshCw, Search, Send, Sparkles,
} from 'lucide-react';
import Globe from './Globe';

const API = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8001';
const JOB_KEY = 'signal.activeResearch';
const STAGES = [
  ['searching', 'Finding sources'],
  ['analyzing', 'Analyzing evidence'],
  ['writing', 'Writing report'],
  ['validating', 'Checking report'],
  ['saving', 'Saving report'],
];
const SUGGESTIONS = ['Electric bicycle market', 'AI adoption in retail', 'Sustainable packaging'];
const formatDate = (value) => value ? new Date(value).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' }) : '';

async function api(path, options) {
  const response = await fetch(`${API}${path}`, options);
  const data = await response.json();
  if (!response.ok) {
    const error = new Error(typeof data.detail === 'string' ? data.detail : 'The request could not be completed.');
    error.status = response.status;
    throw error;
  }
  return data;
}

const send = (method, data) => ({ method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) });
const reportPath = (id) => `/reports/${encodeURIComponent(id)}`;

function ResearchProgress({ job }) {
  if (!job || ['completed', 'failed'].includes(job.status)) return null;
  const current = STAGES.findIndex(([stage]) => stage === job.stage);
  return (
    <div className={`run-panel ${job.status === 'paused' ? 'run-paused' : ''}`} role="status">
      <div className="run-status">
        {job.status === 'paused' ? <Pause size={15} /> : <LoaderCircle size={15} className="spin" />}
        <span>{job.status === 'paused' ? 'Paused · edit the topic above, then resume' : STAGES[current]?.[1] || 'Starting research'}</span>
      </div>
      <div className="run-steps" aria-label="Research progress">
        {STAGES.map(([stage, label], index) => <div key={stage} title={label} className={index < current ? 'done' : index === current ? 'current' : ''} />)}
      </div>
      {job.status === 'paused' && <small>Any request already in progress can finish. Resuming with a new topic restarts research.</small>}
    </div>
  );
}

function ReportChat({ report }) {
  const [question, setQuestion] = useState('');
  const [messages, setMessages] = useState([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const messagesRef = useRef(null);
  const pending = useRef(null);

  useEffect(() => () => pending.current?.abort(), []);
  useEffect(() => {
    const list = messagesRef.current;
    if (list) list.scrollTop = list.scrollHeight;
  }, [messages, busy]);

  async function ask(event) {
    event.preventDefault();
    const value = question.trim();
    if (!value || busy) return;
    const previous = messages.at(-1)?.question || '';
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true);
    setError('');
    try {
      const answer = await api(`${reportPath(report.id)}/questions`, {
        ...send('POST', { question: value, previous_question: previous }), signal: controller.signal,
      });
      setMessages((items) => [...items, { question: value, ...answer }]);
      setQuestion('');
    } catch (error) {
      if (!controller.signal.aborted) setError(error.message);
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  return (
    <div className="report-chat">
      {messages.length === 0 && <div className="chat-intro"><div className="feature-icon"><MessageSquare size={22} /></div><div><h3>Ask this report</h3><p>Get answers grounded in the report, with passages you can check.</p></div></div>}
      <div className="chat-messages" ref={messagesRef} aria-live="polite">
        {messages.map((message, index) => (
          <div className="chat-pair" key={index}>
            <p className="question-bubble">{message.question}</p>
            <div className="answer-bubble">
              <div className="answer-label"><Sparkles size={14} /> Signal</div>
              <div className="markdown-body"><ReactMarkdown>{message.answer}</ReactMarkdown></div>
              {message.citations?.map((citation) => (
                <details className="citation" key={citation.index}>
                  <summary><span>[{citation.index}] {citation.heading}</span><ChevronRight size={14} /></summary>
                  <p>{citation.excerpt}</p>
                </details>
              ))}
            </div>
          </div>
        ))}
        {busy && <p className="chat-wait"><LoaderCircle className="spin" size={15} /> Reading the report…</p>}
      </div>
      {error && <p className="error-text" role="alert">{error}</p>}
      <form className="chat-form" onSubmit={ask}>
        <input aria-label="Question about the report" maxLength={800} placeholder="What are the biggest market risks?" value={question} onChange={(event) => setQuestion(event.target.value)} disabled={busy} />
        <button type="submit" className="primary-button" disabled={!question.trim() || busy} aria-label="Send question"><Send size={17} /></button>
      </form>
    </div>
  );
}

function ReportViewer({ report, active }) {
  const [tab, setTab] = useState('report');
  const wordCount = report?.report_content?.trim().split(/\s+/).length ?? 0;
  return (
    <section className="panel viewer" aria-label="Report viewer">
      <div className="panel-top viewer-top">
        <div className="panel-heading"><div className="small-icon"><Layers3 size={17} /></div><h2>Report workspace</h2></div>
        {report && <div className="downloads">
          <a className="outline-button" href={`${API}${reportPath(report.id)}/download?format=pdf`}><ArrowDownToLine size={15} /> PDF</a>
          <a className="outline-button markdown-download" href={`${API}${reportPath(report.id)}/download?format=md`} aria-label="Download Markdown report">MD</a>
        </div>}
      </div>
      {!report ? (
        <div className="empty-report">
          <div className="empty-visual"><span /><span /><BookOpen size={29} /></div>
          <h3>{active ? 'Research in progress' : 'Your report will appear here'}</h3>
          <p>{active ? 'Follow the progress above. The report will open when it is ready.' : 'Start a research run or choose a report from your library.'}</p>
        </div>
      ) : (
        <>
          <div className="report-heading"><h3>{report.topic}</h3><p>{formatDate(report.created_at)} <span>·</span> {wordCount.toLocaleString()} words</p>{report.storage_warning && <p className="error-text">{report.storage_warning}</p>}</div>
          <div className="report-tabs" aria-label="Report view">
            <button type="button" aria-pressed={tab === 'report'} onClick={() => setTab('report')}><FileText size={16} /> Report</button>
            <button type="button" aria-pressed={tab === 'chat'} onClick={() => setTab('chat')}><MessageSquare size={16} /> Ask report</button>
          </div>
          <article className="markdown-body report-content" hidden={tab !== 'report'}><ReactMarkdown>{report.report_content}</ReactMarkdown></article>
          <div hidden={tab !== 'chat'}><ReportChat report={report} /></div>
        </>
      )}
    </section>
  );
}

function App() {
  const [topic, setTopic] = useState('');
  const [job, setJob] = useState(() => {
    const id = localStorage.getItem(JOB_KEY);
    return id ? { id, status: 'loading' } : null;
  });
  const [changing, setChanging] = useState(false);
  const [actionError, setActionError] = useState('');
  const [reports, setReports] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [historyWarning, setHistoryWarning] = useState('');
  const [connected, setConnected] = useState(null);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [historyFilter, setHistoryFilter] = useState('');
  const [historySearch, setHistorySearch] = useState(false);
  const [navigation, setNavigation] = useState('workspace');
  const topicRef = useRef(null);
  const libraryRef = useRef(null);
  const viewerRef = useRef(null);
  const active = Boolean(job && !['completed', 'failed'].includes(job.status));
  const paused = job?.status === 'paused';
  const report = reports.find((item) => item.id === selectedId);

  const loadReports = useCallback(async () => {
    setHistoryLoading(true);
    try {
      const data = await api('/reports');
      setReports(data.data || []);
      setSelectedId((id) => id || data.data?.[0]?.id || null);
      setConnected(true);
      setHistoryWarning(data.warning || '');
    } catch (error) {
      setConnected(false);
      setHistoryWarning(error.message);
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  useEffect(() => { loadReports(); }, [loadReports]);

  useEffect(() => {
    if (!active || changing) return;
    const controller = new AbortController();
    let timer;
    const poll = async () => {
      try {
        const next = await api(`/research/jobs/${job.id}`, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setJob(next);
        if (job.status === 'loading') setTopic(next.topic);
        if (next.status === 'completed') {
          localStorage.removeItem(JOB_KEY);
          setReports((items) => [next.report, ...items.filter((item) => item.id !== next.report.id)]);
          setSelectedId(next.report.id);
          setTopic('');
          return;
        }
        if (next.status === 'failed') {
          localStorage.removeItem(JOB_KEY);
          return;
        }
      } catch (error) {
        if (controller.signal.aborted) return;
        if (error.status === 404) {
          localStorage.removeItem(JOB_KEY);
          setJob(null);
          setActionError(error.message);
          return;
        }
      }
      timer = window.setTimeout(poll, 1700);
    };
    poll();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [job?.id, job?.status, active, changing]);

  async function manageRun(action) {
    setChanging(true);
    setActionError('');
    try {
      const next = action === 'start'
        ? await api('/research/jobs', send('POST', { topic: topic.trim() }))
        : await api(`/research/jobs/${job.id}`, send('PATCH', { action, ...(action === 'resume' ? { topic: topic.trim() } : {}) }));
      localStorage.setItem(JOB_KEY, next.id);
      setJob(next);
      if (action === 'pause') window.setTimeout(() => topicRef.current?.focus(), 0);
    } catch (error) {
      setActionError(error.message);
    } finally {
      setChanging(false);
    }
  }

  const goToWorkspace = () => {
    setNavigation('workspace');
    window.scrollTo({ top: 0, behavior: 'smooth' });
    if (!active || paused) topicRef.current?.focus({ preventScroll: true });
  };
  const goToLibrary = () => {
    setNavigation('library');
    libraryRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };
  const filteredReports = reports.filter((item) => item.topic.toLowerCase().includes(historyFilter.trim().toLowerCase()));

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <button type="button" className="brand" onClick={goToWorkspace} aria-label="Signal workspace"><div className="brand-mark"><AudioLines size={22} /></div><div><strong>Signal<span>.</span></strong><small>Market intelligence</small></div></button>
        <nav className="side-nav" aria-label="Main navigation">
          <button type="button" className={navigation === 'workspace' ? 'nav-active' : ''} onClick={goToWorkspace}><Compass size={18} /><span>Workspace</span></button>
          <button type="button" className={navigation === 'library' ? 'nav-active' : ''} onClick={goToLibrary}><BookOpen size={18} /><span>Report library</span></button>
        </nav>
      </aside>
      <main className="main-shell">
        <header className="topbar">
          <div className="breadcrumb"><Compass size={17} /><span>Workspace</span><ChevronRight size={15} /><strong>Market research</strong></div>
          <div className={`connection ${connected === true ? 'online' : ''}`}><i />{connected === true ? 'API connected' : connected === false ? 'API unavailable' : 'Connecting'}</div>
        </header>
        <div className="workspace">
          <section className="hero" aria-labelledby="main-title">
            <Globe />
            <div className="hero-content">
              <div className="hero-label"><Sparkles size={15} /> New research</div>
              <h1 id="main-title">Market intelligence<span>.</span></h1>
              <p>Explore a market, build an evidence-backed report, and ask questions about what you find.</p>
              <form className={`research-form ${paused ? 'form-paused' : ''}`} onSubmit={(event) => { event.preventDefault(); if (topic.trim() && !changing && (!active || paused)) manageRun(paused ? 'resume' : 'start'); }}>
                <div className="research-input">{paused ? <Pencil size={19} /> : <Search size={19} />}<input ref={topicRef} aria-label={paused ? 'Edit research topic' : 'Research topic'} placeholder="What market do you want to explore?" value={topic} maxLength={300} onChange={(event) => { setTopic(event.target.value); setActionError(''); }} readOnly={active && !paused} /></div>
                {active && !paused
                  ? <button type="button" className="primary-button" disabled={changing || job.status !== 'running'} onClick={() => manageRun('pause')}><Pause size={16} /> <span>Pause</span></button>
                  : <button type="submit" className="primary-button" disabled={changing || !topic.trim()}>{changing ? <LoaderCircle size={16} className="spin" /> : paused ? <Play size={16} /> : null}<span>{paused ? 'Resume' : 'Start research'}</span>{!paused && !changing && <ArrowRight size={17} />}</button>}
              </form>
              {active ? <ResearchProgress job={job} /> : <div className="suggestions"><span>Try</span>{SUGGESTIONS.map((sample) => <button key={sample} type="button" onClick={() => { setTopic(sample); setActionError(''); topicRef.current?.focus(); }}>{sample}</button>)}</div>}
              {(actionError || job?.error) && <p className="error-text hero-error" role="alert">{actionError || job.error}</p>}
            </div>
          </section>
          <div className="dashboard-grid">
            <section className="panel report-library" ref={libraryRef} aria-label="Report library">
              <div className="panel-top">
                <div className="panel-heading"><div className="small-icon"><BookOpen size={17} /></div><h2>Report library</h2></div>
                <div className="panel-actions"><button type="button" className="icon-button" aria-label="Search reports" aria-pressed={historySearch} onClick={() => { setHistorySearch((show) => !show); setHistoryFilter(''); }}><Search size={16} /></button><button type="button" className="icon-button" title="Refresh reports" aria-label="Refresh reports" onClick={loadReports} disabled={historyLoading}><RefreshCw size={16} className={historyLoading ? 'spin' : ''} /></button></div>
              </div>
              {historySearch && <div className="library-search"><Search size={14} /><input autoFocus aria-label="Filter reports" placeholder="Search titles" value={historyFilter} onChange={(event) => setHistoryFilter(event.target.value)} /></div>}
              {historyWarning && <p className="error-text library-warning" role="alert">{historyWarning}</p>}
              <div className="library-list">
                {filteredReports.map((item) => <button type="button" className={`report-row ${item.id === selectedId ? 'selected' : ''}`} key={item.id} aria-current={item.id === selectedId ? 'true' : undefined} onClick={() => { setSelectedId(item.id); if (window.innerWidth <= 780) viewerRef.current?.scrollIntoView({ behavior: 'smooth' }); }}><div className="report-row-icon"><FileText size={17} /></div><div><strong>{item.topic}</strong><small>{formatDate(item.created_at)}</small></div><ArrowUpRight size={15} className="row-arrow" /></button>)}
                {!filteredReports.length && <div className="library-empty"><p>{historyLoading ? 'Loading reports…' : historyFilter ? 'No matching reports.' : 'No reports yet.'}</p>{!active && !historyLoading && !historyFilter && <button type="button" className="text-button" onClick={goToWorkspace}><Plus size={15} /> Start research</button>}</div>}
              </div>
              <div className="library-footer">{reports.length} {reports.length === 1 ? 'report' : 'reports'}</div>
            </section>
            <div ref={viewerRef} className="viewer-container"><ReportViewer key={report?.id || 'empty'} report={report} active={active} /></div>
          </div>
        </div>
      </main>
    </div>
  );
}

export default App;
