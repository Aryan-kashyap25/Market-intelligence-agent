import { useCallback, useEffect, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  ArrowDownToLine, ArrowRight, ArrowUpRight, AudioLines, BookOpen, ChevronRight,
  Compass, FileText, Layers3, LoaderCircle, MessageSquare, Pause, Pencil, Play, Plus,
  RefreshCw, Search, Send, Sparkles, CalendarClock, Copy, GitCompareArrows,
} from 'lucide-react';
import Globe from './Globe';
import { MetricsChart, ResearchGate, ResearchOptions, Watchlist } from './ResearchControls';

const API = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8001';
const JOB_KEY = 'signal.activeResearch';
const STAGES = [
  ['clarifying', 'Checking research scope'],
  ['searching', 'Finding sources'],
  ['approving', 'Preparing source approval'],
  ['collecting', 'Reading approved sources'],
  ['analyzing', 'Analyzing evidence'],
  ['reviewing', 'Reviewing evidence'],
  ['writing', 'Writing report'],
  ['validating', 'Checking report'],
  ['saving', 'Saving report'],
];
const SUGGESTIONS = ['Electric bicycle market', 'AI adoption in retail', 'Sustainable packaging'];
const formatDate = (value) => value ? new Date(value).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' }) : '';
const anchor = (heading) => `report-${String(heading).toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'section'}`;
const markdownComponents = {
  ...Object.fromEntries(['h1', 'h2', 'h3', 'h4', 'h5', 'h6'].map((Tag) => [Tag, ({ children }) => <Tag id={anchor(children)}>{children}</Tag>])),
  table: ({ children }) => <div className="report-table"><table>{children}</table></div>,
  strong: ({ children }) => ['High', 'Medium', 'Low'].includes(children)
    ? <span className={`confidence confidence-${children.toLowerCase()}`}>{children}</span> : <strong>{children}</strong>,
  a: ({ href, children }) => href?.startsWith('#') ? <a href={href}>{children}</a> : <a href={href} target="_blank" rel="noreferrer">{children}</a>,
};

async function api(path, options) {
  const response = await fetch(`${API}${path}`, options);
  if (response.status === 204) return null;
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
  if (!job || ['completed', 'failed', 'waiting'].includes(job.status)) return null;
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

function ReportChat({ report, jumpToSection }) {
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
              <div className="markdown-body"><ReactMarkdown remarkPlugins={[remarkGfm]}>{message.answer}</ReactMarkdown></div>
              {message.citations?.map((citation) => (
                <details className="citation" key={citation.index}>
                  <summary><span>[{citation.index}] {citation.heading}</span><ChevronRight size={14} /></summary>
                  <p>{citation.excerpt}</p>
                  <div className="citation-links">
                    <button className="text-button" type="button" onClick={() => jumpToSection(citation.anchor)}>Open report section</button>
                    {citation.urls?.map((url, index) => <a key={url} href={url} target="_blank" rel="noreferrer">Source {index + 1} <ArrowUpRight size={13} /></a>)}
                  </div>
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

function ReportViewer({ report, active, onWatch }) {
  const [tab, setTab] = useState('report');
  const [criterion, setCriterion] = useState('');
  const [hours, setHours] = useState(168);
  const [shareLink, setShareLink] = useState('');
  const [notice, setNotice] = useState('');
  const wordCount = report?.report_content?.trim().split(/\s+/).length ?? 0;
  const battlecard = report?.report_content?.split(/^## Competitive battlecard[ \t]*$/im)[1]?.split(/^## /m)[0]?.trim() || '';
  const visibleBattlecard = battlecard.split('\n').filter((line, index) => index < 2 || !criterion || line.split('|')[1]?.trim() === criterion).join('\n');

  function jumpToSection(section) {
    setTab('report');
    window.requestAnimationFrame(() => document.getElementById(section)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' }));
  }

  async function share() {
    const link = new URL(window.location.href);
    link.searchParams.set('report', report.id);
    try {
      await navigator.clipboard.writeText(link.href);
      setNotice('Dashboard link copied. Use the HTML export to share a standalone copy.');
    } catch {
      setShareLink(link.href);
    }
  }
  return (
    <section className="panel viewer" aria-label="Report viewer">
      <div className="panel-top viewer-top">
        <div className="panel-heading"><div className="small-icon"><Layers3 size={17} /></div><h2>Report workspace</h2></div>
        {report && <div className="downloads">
          <button className="outline-button" type="button" onClick={share}><Copy size={14} /> Share</button>
          <details className="export-menu">
            <summary className="outline-button"><ArrowDownToLine size={15} /> Export</summary>
            <div>{[['pdf', 'PDF'], ['html', 'HTML'], ['md', 'Full Markdown'], ['brief', 'Executive brief']].map(([format, label]) =>
              <a key={format} href={`${API}${reportPath(report.id)}/download?format=${format}`}>{label}</a>)}</div>
          </details>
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
          {report.reused && <p className="report-meta">Reused a recent matching report. Select Refresh sources for a new run.</p>}
          {report.failed_sources?.length > 0 && <p className="report-meta">{report.failed_sources.length} approved {report.failed_sources.length === 1 ? 'page was' : 'pages were'} unavailable for full-text extraction.</p>}
          {notice && <p className="report-meta" role="status">{notice}</p>}
          {shareLink && <label className="report-meta">Dashboard link<input className="share-link" readOnly value={shareLink} onFocus={(event) => event.target.select()} /></label>}
          {report.can_watch && <div className="watch-setup"><label>Watch approved sources <select value={hours} onChange={(event) => setHours(Number(event.target.value))}><option value={24}>Daily</option><option value={168}>Weekly</option><option value={720}>Every 30 days</option></select></label>
            <button className="outline-button" type="button" onClick={async () => {
              try { await onWatch(report.id, hours); setNotice('Watch added. Open the Watchlist for changes and next run.'); }
              catch (error) { setNotice(error.message); }
            }}><CalendarClock size={14} /> Schedule</button></div>}
          <div className="report-tabs" aria-label="Report view">
            <button type="button" aria-pressed={tab === 'report'} onClick={() => setTab('report')}><FileText size={16} /> Report</button>
            <button type="button" aria-pressed={tab === 'chat'} onClick={() => setTab('chat')}><MessageSquare size={16} /> Ask report</button>
            {battlecard && <button type="button" aria-pressed={tab === 'battlecard'} onClick={() => setTab('battlecard')}><GitCompareArrows size={16} /> Battlecard</button>}
          </div>
          <article id="report-introduction" className="markdown-body report-content" hidden={tab !== 'report'}>
            <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>{report.report_content}</ReactMarkdown>
            <MetricsChart metrics={report.metrics} sources={report.sources} />
            {report.sources?.length > 0 && <section className="report-sources"><h2>Sources</h2><ol>{report.sources.map((source) => <li id={`source-${source.id}`} key={source.id}>
              {source.url ? <a href={source.url} target="_blank" rel="noreferrer">{source.title}</a> : source.title} {source.date && <small>({source.date})</small>}
            </li>)}</ol></section>}
          </article>
          <div hidden={tab !== 'chat'}><ReportChat report={report} jumpToSection={jumpToSection} /></div>
          {battlecard && <div className="markdown-body report-content" hidden={tab !== 'battlecard'}>
            <label className="battlecard-filter">Show criteria <select value={criterion} onChange={(event) => setCriterion(event.target.value)}><option value="">All criteria</option>{['Pricing', 'Features', 'Recent launches', 'Positioning'].map((label) => <option key={label}>{label}</option>)}</select></label>
            <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>{visibleBattlecard}</ReactMarkdown>
          </div>}
        </>
      )}
    </section>
  );
}

function App() {
  const [topic, setTopic] = useState('');
  const [mode, setMode] = useState('research');
  const [companies, setCompanies] = useState(['', '', '']);
  const [files, setFiles] = useState([]);
  const [fileError, setFileError] = useState('');
  const [refresh, setRefresh] = useState(false);
  const [watches, setWatches] = useState([]);
  const [job, setJob] = useState(() => {
    const id = localStorage.getItem(JOB_KEY);
    return id ? { id, status: 'loading' } : null;
  });
  const [changing, setChanging] = useState(false);
  const [actionError, setActionError] = useState('');
  const [reports, setReports] = useState([]);
  const [selectedId, setSelectedId] = useState(() => new URLSearchParams(window.location.search).get('report'));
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
  const companyNames = companies.map((name) => name.trim()).filter(Boolean);
  const comparisonReady = new Set(companyNames.map((name) => name.toLowerCase())).size >= 2;
  const ready = paused ? Boolean(topic.trim()) : mode === 'comparison' ? comparisonReady : Boolean(topic.trim());
  const report = reports.find((item) => item.id === selectedId);

  const loadReports = useCallback(async () => {
    setHistoryLoading(true);
    try {
      const data = await api('/reports');
      setReports(data.data || []);
      setSelectedId((id) => data.data?.some((item) => item.id === id) ? id : data.data?.[0]?.id || null);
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

  const loadWatches = useCallback(async () => {
    try { setWatches(await api('/watchlist')); } catch { /* The research workspace stays usable. */ }
  }, []);

  useEffect(() => {
    loadWatches();
    const timer = window.setInterval(loadWatches, 60000);
    return () => window.clearInterval(timer);
  }, [loadWatches]);

  async function addWatch(reportId, hours) {
    await api('/watchlist', send('POST', { report_id: reportId, hours }));
    await loadWatches();
  }

  async function removeWatch(id) {
    try {
      await api(`/watchlist/${id}`, { method: 'DELETE' });
      await loadWatches();
    } catch (error) { setActionError(error.message); }
  }

  async function selectWatchReport(id) {
    await loadReports();
    setSelectedId(id);
  }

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

  async function manageRun(action, fields = {}) {
    setChanging(true);
    setActionError('');
    try {
      let next;
      if (action === 'start') {
        const input = { topic: topic.trim() || companyNames.join(' vs '), companies: mode === 'comparison' ? companyNames : [], refresh };
        if (files.length) {
          const upload = new FormData();
          upload.append('request', JSON.stringify(input));
          files.forEach((file) => upload.append('files', file));
          next = await api('/research/jobs/with-documents', { method: 'POST', body: upload });
        } else {
          next = await api('/research/jobs', send('POST', input));
        }
        setTopic(input.topic);
        setFiles([]);
      } else {
        next = await api(`/research/jobs/${job.id}`, send('PATCH', { action, ...fields, ...(action === 'resume' ? { topic: topic.trim() } : {}) }));
      }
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
              <form className={`research-form ${paused ? 'form-paused' : ''}`} onSubmit={(event) => { event.preventDefault(); if (ready && !changing && (!active || paused)) manageRun(paused ? 'resume' : 'start'); }}>
                <div className="research-input">{paused ? <Pencil size={19} /> : <Search size={19} />}<input ref={topicRef} aria-label={paused ? 'Edit research topic' : 'Research topic'} placeholder="What market do you want to explore?" value={topic} maxLength={300} onChange={(event) => { setTopic(event.target.value); setActionError(''); }} readOnly={active && !paused} /></div>
                {job?.status === 'waiting' ? <span className="waiting-label">Input required</span> : active && !paused
                  ? <button type="button" className="primary-button" disabled={changing || job.status !== 'running'} onClick={() => manageRun('pause')}><Pause size={16} /> <span>Pause</span></button>
                  : <button type="submit" className="primary-button" disabled={changing || !ready}>{changing ? <LoaderCircle size={16} className="spin" /> : paused ? <Play size={16} /> : null}<span>{paused ? 'Resume' : 'Start research'}</span>{!paused && !changing && <ArrowRight size={17} />}</button>}
              </form>
              {!active && <ResearchOptions {...{ mode, setMode, companies, setCompanies, files, setFiles, refresh, setRefresh, fileError, setFileError }} busy={changing} />}
              {active ? <ResearchProgress job={job} /> : <div className="suggestions"><span>Try</span>{SUGGESTIONS.map((sample) => <button key={sample} type="button" onClick={() => { setTopic(sample); setActionError(''); topicRef.current?.focus(); }}>{sample}</button>)}</div>}
              {(actionError || job?.error) && <p className="error-text hero-error" role="alert">{actionError || job.error}</p>}
            </div>
          </section>
          {job?.pending && <ResearchGate key={`${job.id}-${job.pending.kind}`} pending={job.pending} busy={changing} submit={manageRun} />}
          <div className="dashboard-grid">
            <div className="library-column">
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
            <Watchlist watches={watches} remove={removeWatch} selectReport={selectWatchReport} />
            </div>
            <div ref={viewerRef} className="viewer-container"><ReportViewer key={report?.id || 'empty'} report={report} active={active} onWatch={addWatch} /></div>
          </div>
        </div>
      </main>
    </div>
  );
}

export default App;
