import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './styles.css';

type Claim = {field: string; statement: string; quote: string; citation: number; physical_page: number; quantities: {value: string; operator: string; unit: string}[]};
type Verification = {supported?: boolean; review_required?: boolean; reason?: string; evidence_check?: {valid: boolean; claims: Claim[]; errors: string[]; conflicts: {reason: string}[]; scope?: string}};
type Source = {citation: number; title?: string; nct_id?: string; section?: string; url?: string; physical_page?: number; excerpt?: string};
type ChatEvent = {type: string; request_id?: string; event_id?: number; agent?: string; status?: string; content?: string; duration_ms?: number; sources?: Source[]; verification?: Verification};
type Run = {request_id: string; run_token: string; query: string; status: string; cursor: number; result?: ChatEvent; review?: {decision: string; note: string}};
let serverAccessKey = ''; // Memory only; run ownership capabilities are separate.
const STORAGE = 'clinical-analyst-runs-v5';
const active = (r: Run) => ['queued', 'running', 'interrupted'].includes(r.status);
function restored(): Run[] {
  try {
    const value = JSON.parse(localStorage.getItem(STORAGE) || '[]');
    return Array.isArray(value) ? value.filter(r => typeof r.request_id === 'string' && typeof r.run_token === 'string' && typeof r.query === 'string').slice(-256) : [];
  } catch { return []; }
}
async function api(path: string, method: string, token?: string, body?: object) {
  const response = await fetch(path, {method, headers: {'Content-Type': 'application/json', ...(serverAccessKey ? {'X-Analyst-Key': serverAccessKey} : {}), ...(token ? {Authorization: `Bearer ${token}`} : {})}, ...(body ? {body: JSON.stringify(body)} : {})});
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : `Request failed (${response.status})`);
  return data;
}

const App: React.FC = () => {
  const [runs, setRuns] = useState<Run[]>(restored);
  const handles = useRef(runs);
  const [trace, setTrace] = useState<ChatEvent[]>([]);
  const [input, setInput] = useState('');
  const [error, setError] = useState('');
  const [connected, setConnected] = useState(false);
  const [creating, setCreating] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);
  const attached = useRef(new Set<string>());
  function save(next: Run[]) {
    // Persist capability and cursor together before reflecting them in the UI.
    localStorage.setItem(STORAGE, JSON.stringify(next));
    handles.current = next; setRuns(next);
  }
  function attach(run: Run) {
    if (wsRef.current?.readyState !== WebSocket.OPEN || attached.current.has(run.request_id)) return;
    attached.current.add(run.request_id);
    wsRef.current.send(JSON.stringify({run_id: run.request_id, run_token: run.run_token, after_event_id: run.cursor || 0}));
  }
  useEffect(() => {
    let stopped = false;
    let retry: ReturnType<typeof setTimeout>;
    const connect = () => {
      if (stopped) return;
      const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws';
      const ws = new WebSocket(`${scheme}://${window.location.host}/ws/chat/${crypto.randomUUID()}`);
      wsRef.current = ws;
      ws.onopen = () => {
        if (stopped) { ws.close(); return; }
        attached.current.clear(); setConnected(true);
        handles.current.filter(active).forEach(attach);
      };
      ws.onmessage = event => {
        let data: ChatEvent;
        try { data = JSON.parse(event.data); } catch { return; }
        const current = handles.current.find(r => r.request_id === data.request_id);
        if (!current) { if (data.type === 'error') setError(data.content || 'Run unavailable'); return; }
        if (data.event_id !== undefined && data.event_id <= (current.cursor || 0)) return;
        const next = {...current, cursor: data.event_id ?? current.cursor};
        if (data.type === 'answer') next.result = data;
        if (data.type === 'status' && data.status) next.status = data.status;
        if (data.type === 'done') next.status = data.status || 'completed';
        if (data.type === 'error') next.status = 'failed';
        try { save(handles.current.map(r => r.request_id === next.request_id ? next : r)); }
        catch { setError('Browser storage is full. Keep this page open and remove old runs.'); }
        if (['thought', 'status', 'error'].includes(data.type)) setTrace(prev => [...prev.slice(-499), data]);
        if (data.type === 'done' || data.type === 'error') attached.current.delete(current.request_id);
      };
      ws.onclose = () => { setConnected(false); attached.current.clear(); if (!stopped) retry = setTimeout(connect, 2000); };
      ws.onerror = () => ws.close();
    };
    connect();
    return () => { stopped = true; clearTimeout(retry); wsRef.current?.close(); };
  }, []);

  async function sendMessage() {
    const query = input.trim();
    if (!query || creating || !connected) return;
    setCreating(true); setError('');
    try {
      const created = await api('/runs', 'POST', undefined, {query});
      const run: Run = {...created, query, cursor: 0};
      try { save([...handles.current, run]); }
      catch {
        await api(`/runs/${run.request_id}`, 'DELETE', run.run_token);
        throw new Error('Cannot save a run handle. Free browser storage before sending.');
      }
      setInput(''); attach(run);
    } catch (e) { setError((e as Error).message); }
    finally { setCreating(false); }
  }
  async function resume(run: Run) {
    try {
      await api(`/runs/${run.request_id}/resume`, 'POST', run.run_token);
      const next = {...run, status: 'queued'};
      save(handles.current.map(r => r.request_id === run.request_id ? next : r));
      attach(next);
    } catch (e) { setError((e as Error).message); }
  }
  async function remove(run: Run) {
    try {
      await api(`/runs/${run.request_id}`, 'DELETE', run.run_token);
      save(handles.current.filter(r => r.request_id !== run.request_id));
    } catch (e) { setError((e as Error).message); }
  }
  async function review(run: Run, decision: string) {
    try {
      const value = await api(`/runs/${run.request_id}/review`, 'POST', run.run_token, {decision, note: 'Recorded from evidence review panel.'});
      save(handles.current.map(r => r.request_id === run.request_id ? {...r, review: value} : r));
    } catch (e) { setError((e as Error).message); }
  }
  return <div className="app">
    <div className="chat-panel">
      <h1>Autonomous Clinical Trial Analyst</h1>
      <p className="subtitle">Protocol evidence from retrieval, analysis and verification agents. Run history is saved on this browser.</p>
      <p role="status">{connected ? 'Connected' : 'Reconnecting…'} · {runs.filter(active).length} questions in progress</p>
      <label className="access-key">Server access key (if required) <input type="password" autoComplete="off" onChange={e => {serverAccessKey = e.target.value;}} aria-label="Server access key"/></label>
      {error && <p role="alert">{error}</p>}
      <div className="chat-window" aria-live="polite">
        {runs.map(run => <React.Fragment key={run.request_id}>
          <div className="message user"><small>Question {run.request_id.slice(0, 8)} · {run.status.replace('_', ' ')}</small><p>{run.query}</p>
            {['failed', 'interrupted'].includes(run.status) && <button disabled={!connected} onClick={() => resume(run)}>Resume unfinished stages</button>}
            {!active(run) && <button onClick={() => remove(run)}>Delete saved run</button>}
          </div>
          {run.result && <div className="message agent">
            <strong>{run.result.verification?.supported ? 'Supported by verifier' : 'Abstained'}{run.status === 'review_required' ? ' · Review required' : ''}</strong>
            <p>{run.result.content}</p>
            {run.result.verification?.evidence_check && <details><summary>Quote, page and numeric checks</summary>
              <p>{run.result.verification.evidence_check.scope || 'Literal source fidelity checks; not independent clinical validation.'}</p>
              {run.result.verification.evidence_check.errors.map((e, i) => <p key={i}>{e}</p>)}
              {run.result.verification.evidence_check.conflicts.map((c, i) => <p key={i}>{c.reason}</p>)}
              {run.result.verification.evidence_check.claims.map((c, i) => <div className="evidence-card" key={i}>
                <strong>{c.field} · [{c.citation}] PDF page {c.physical_page}</strong><p>{c.statement}</p><blockquote>{c.quote}</blockquote>
                <small>{c.quantities.map(q => `${q.operator} ${q.value} ${q.unit}`).join(' · ')}</small>
              </div>)}
            </details>}
            {run.status === 'review_required' && <div className="review-actions"><p>Review records your disposition and keeps the answer abstained.</p>
              {run.review ? <small>Recorded: {run.review.decision}</small> : <><button onClick={() => review(run, 'acknowledge')}>Acknowledge review</button><button onClick={() => review(run, 'reject')}>Reject evidence</button></>}
            </div>}
            <div className="sources">{run.result.sources?.map(s => <div key={s.citation}>[{s.citation}] {s.url && /^https:\/\/(clinicaltrials\.gov|cdn\.clinicaltrials\.gov)\//.test(s.url)
              ? <a href={s.url} target="_blank" rel="noreferrer">{s.title || s.nct_id || 'Protocol'}</a> : s.title || s.nct_id || 'Protocol'}{s.physical_page ? ` — PDF page ${s.physical_page}` : ''}
              {s.excerpt && <details><summary>Retrieved evidence</summary><p>{s.excerpt}</p></details>}
            </div>)}</div>
          </div>}
        </React.Fragment>)}
      </div>
      <div className="input-row"><input aria-label="Clinical trial question" maxLength={4000} value={input} onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && sendMessage()} placeholder="Ask about a clinical trial protocol…"/>
        <button disabled={!connected || !input.trim() || creating || runs.filter(active).length >= 32} onClick={sendMessage}>Send</button></div>
    </div>
    <div className="trace-panel"><h2>Live workflow monitor</h2><div className="trace-window" aria-live="polite">
      {trace.map((t, i) => <div key={i} className="trace-entry"><small>{t.request_id?.slice(0, 8)} · {t.agent || 'Workflow'} · {t.status || t.type}{t.duration_ms !== undefined ? ` · ${Math.round(t.duration_ms)} ms` : ''}</small><div>{t.content}</div></div>)}
    </div></div>
  </div>;
};
createRoot(document.getElementById('root')!).render(<App/>);
