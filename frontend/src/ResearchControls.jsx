import { useState } from 'react';
import { ArrowRight, CalendarClock, Check, ExternalLink, GitCompareArrows, Paperclip, X } from 'lucide-react';

export function ResearchOptions({ mode, setMode, companies, setCompanies, files, setFiles, refresh, setRefresh, busy, fileError, setFileError }) {
  function chooseFiles(event) {
    const selected = Array.from(event.target.files || []);
    event.target.value = '';
    if (files.length + selected.length > 4 || selected.some((file) => file.size > 8 * 1024 * 1024)) {
      setFileError('Choose up to four files, no more than 8 MB each.');
      return;
    }
    setFileError('');
    setFiles([...files, ...selected]);
  }

  return (
    <div className="research-options">
      <div className="option-controls">
        <button type="button" className="outline-button" aria-pressed={mode === 'comparison'} disabled={busy} onClick={() => setMode(mode === 'comparison' ? 'research' : 'comparison')}>
          <GitCompareArrows size={15} /> Compare companies
        </button>
        <label className="outline-button upload-control"><Paperclip size={15} /> Add PDF, PPTX or CSV
          <input aria-label="Add research documents" type="file" accept=".pdf,.pptx,.csv" multiple disabled={busy} onChange={chooseFiles} />
        </label>
        <label className="check-control"><input type="checkbox" checked={refresh} onChange={(event) => setRefresh(event.target.checked)} disabled={busy} /> Refresh sources</label>
      </div>
      {mode === 'comparison' && <div className="company-inputs">
        {companies.map((company, index) => <input key={index} aria-label={'Company ' + (index + 1)} placeholder={'Company ' + (index + 1) + (index === 2 ? ' (optional)' : '')} value={company} maxLength={100} disabled={busy}
          onChange={(event) => setCompanies(companies.map((name, position) => position === index ? event.target.value : name))} />)}
      </div>}
      {files.length > 0 && <ul className="attached-files" aria-label="Attached documents">
        {files.map((file, index) => <li key={index}><Paperclip size={13} /><span>{file.name}</span><button type="button" aria-label={'Remove ' + file.name} disabled={busy} onClick={() => setFiles(files.filter((_, position) => index !== position))}><X size={15} /></button></li>)}
      </ul>}
      {files.length > 0 && <small className="upload-note">Use non-confidential documents with the default free models. Relevant excerpts are sent to OpenRouter.</small>}
      {fileError && <p className="error-text" role="alert">{fileError}</p>}
    </div>
  );
}

export function ResearchGate({ pending, busy, submit }) {
  const [answers, setAnswers] = useState({});
  const [selected, setSelected] = useState(() => pending.sources?.map((item) => item.url) || []);
  const [custom, setCustom] = useState('');
  const clarification = pending.kind === 'clarification';
  const customUrls = custom.split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
  const valid = clarification ? pending.questions.every((item) => answers[item.id]?.trim()) : Boolean(selected.length || customUrls.length || pending.documents.length);
  return (
    <form className="panel research-gate" onSubmit={(event) => {
      event.preventDefault();
      if (valid && !busy) submit(clarification ? 'clarify' : 'approve', clarification ? { answers } : { selected_urls: selected, custom_urls: customUrls });
    }}>
      <div className="gate-head"><div className="small-icon"><Check size={16} /></div><div>
        <h2>{clarification ? 'Clarify your research scope' : 'Review sources'}</h2>
        <p>{clarification ? 'Set the region, audience, and timeframe before research begins.' : 'Select the sources to use and add any URLs the team should check.'}</p>
      </div></div>
      {clarification ? <div className="gate-fields">
        {pending.questions.map((item) => <label key={item.id}>{item.label}<input required maxLength={200} placeholder={item.example} value={answers[item.id] || ''} onChange={(event) => setAnswers({ ...answers, [item.id]: event.target.value })} /></label>)}
      </div> : <>
        <ul className="approval-sources">
          {pending.sources.map((source) => <li key={source.url}>
            <label><input type="checkbox" checked={selected.includes(source.url)}
              onChange={(event) => setSelected(event.target.checked ? [...selected, source.url] : selected.filter((url) => url !== source.url))} />
              <span>{source.title}<small>{source.url}</small>{source.snippet && <span className="source-snippet">{source.snippet}</span>}</span>
            </label>
            <a aria-label={'Open ' + source.title} href={source.url} target="_blank" rel="noreferrer"><ExternalLink size={15} /></a>
          </li>)}
        </ul>
        {pending.documents.length > 0 && <p className="upload-note">Attached evidence: {pending.documents.join(', ')}</p>}
        <label className="gate-field">Add public URLs<textarea rows={3} placeholder="One URL per line" value={custom} onChange={(event) => setCustom(event.target.value)} /></label>
      </>}
      <button type="submit" className="primary-button" disabled={busy || !valid || customUrls.length > 6}>
        {clarification ? 'Continue to research' : 'Approve and analyze'} <ArrowRight size={16} />
      </button>
      {customUrls.length > 6 && <p className="error-text">Add no more than six custom URLs.</p>}
    </form>
  );
}

export function Watchlist({ watches, remove, selectReport }) {
  if (!watches.length) return null;
  return (
    <section className="panel watchlist-panel" aria-label="Scheduled research">
      <div className="panel-top panel-heading"><div className="small-icon"><CalendarClock size={17} /></div><h2>Watchlist</h2></div>
      <ul>
        {watches.map((watch) => <li key={watch.id}>
          <div className="watch-row"><button className="text-button" type="button" onClick={() => selectReport(watch.report_id)}>{watch.topic}</button>
            <button className="icon-button" type="button" aria-label={'Remove watch for ' + watch.topic} onClick={() => remove(watch.id)}><X size={15} /></button>
          </div>
          <small>Next run {new Date(watch.next_run * 1000).toLocaleString()}</small>
          {watch.summary && <p className="watch-summary">{watch.summary}</p>}
          {watch.failure && <p className="error-text">{watch.failure}</p>}
        </li>)}
      </ul>
    </section>
  );
}

export function MetricsChart({ metrics, sources }) {
  const [selected, setSelected] = useState('');
  const groups = new Map();
  for (const point of metrics || []) {
    const key = `${point.series} (${point.unit})`;
    groups.set(key, [...(groups.get(key) || []), point]);
  }
  if (!groups.size) return null;
  const key = groups.has(selected) ? selected : groups.keys().next().value;
  const points = groups.get(key);
  const scale = Math.max(1, ...points.map((point) => Math.abs(point.value)));
  const lookup = new Map((sources || []).map((source) => [source.id, source]));
  return (
    <section className="metrics-chart" aria-label="Sourced metric comparison">
      <h2>Sourced metrics</h2>
      <label className="battlecard-filter">Metric <select value={key} onChange={(event) => setSelected(event.target.value)}>{Array.from(groups.keys()).map((name) => <option key={name}>{name}</option>)}</select></label>
      <ul>
        {points.map((point, index) => <li key={index}>
          <div className="metric-label"><strong>{point.label}</strong><span>{point.value.toLocaleString()} {point.unit}</span></div>
          <div className="metric-track" aria-hidden="true"><span className={point.value < 0 ? 'negative' : ''} style={{ width: `${Math.abs(point.value) / scale * 100}%` }} /></div>
          <div className="metric-citations">{point.source_ids.map((id) => {
            const source = lookup.get(id);
            return source?.url ? <a key={id} href={source.url} target="_blank" rel="noreferrer" aria-label={source.title}>[{id}]</a> : <a key={id} href={`#source-${id}`}>[{id}]</a>;
          })}</div>
        </li>)}
      </ul>
    </section>
  );
}
