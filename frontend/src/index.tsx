import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './styles.css';

type ChatEvent = {
  type: 'thought' | 'answer' | 'done' | 'error' | 'status';
  request_id?: string; agent?: string; status?: string; content?: string; duration_ms?: number;
  sources?: Source[];
};
type Source = {citation: number; title?: string; nct_id?: string; section?: string; url?: string; physical_page?: number; excerpt?: string};
type Message = { role: 'user' | 'agent'; content: string; requestId: string; sources?: Source[] };

const App: React.FC = () => {
  const [messages, setMessages] = useState<Message[]>([]);
  const [trace, setTrace] = useState<ChatEvent[]>([]);
  const [input, setInput] = useState('');
  const [connected, setConnected] = useState(false);
  const [pending, setPending] = useState<string[]>([]);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    const clientId = crypto.randomUUID();
    const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws';
    const ws = new WebSocket(`${scheme}://${window.location.host}/ws/chat/${clientId}`);
    wsRef.current = ws;
    ws.onopen = () => setConnected(true);
    ws.onmessage = (event) => {
      let data: ChatEvent;
      try { data = JSON.parse(event.data); } catch { return; }
      if (data.type === 'answer' && data.content) {
        setMessages(prev => [...prev, { role: 'agent', content: data.content!, requestId: data.request_id || '', sources: data.sources }]);
      } else if (data.type === 'thought' || data.type === 'status' || data.type === 'error') {
        setTrace(prev => [...prev.slice(-499), data]);
      }
      if (data.type === 'done' || data.type === 'error') {
        setPending(prev => prev.filter(id => id !== data.request_id));
      }
    };
    ws.onclose = () => {
      setConnected(false);
      setPending([]);
      setTrace(prev => [...prev, {type: 'error', content: 'Connection closed. Reload to reconnect.'}]);
    };
    ws.onerror = () => setConnected(false);
    return () => ws.close();
  }, []);

  const sendMessage = () => {
    const query = input.trim();
    if (!query || wsRef.current?.readyState !== WebSocket.OPEN) return;
    const requestId = crypto.randomUUID();
    wsRef.current.send(JSON.stringify({query, request_id: requestId}));
    setMessages(prev => [...prev, {role: 'user', content: query, requestId}]);
    setPending(prev => [...prev, requestId]);
    setInput('');
  };

  return <div className="app">
    <div className="chat-panel">
      <h1>Autonomous Clinical Trial Analyst</h1>
      <p className="subtitle">Explore protocol evidence with retrieval, analysis and verification agents.</p>
      <p role="status">{connected ? 'Connected' : 'Disconnected'} · {pending.length} questions in progress</p>
      <div className="chat-window" aria-live="polite">
        {messages.map((m, i) => <div key={i} className={`message ${m.role}`}>
          <small>Question {m.requestId.slice(0, 8)}</small><br/><span>{m.content}</span>
          {m.sources && <div className="sources">{m.sources.map(s => <div key={s.citation}>
            [{s.citation}] {s.url && /^https:\/\/(clinicaltrials\.gov|cdn\.clinicaltrials\.gov)\//.test(s.url)
              ? <a href={s.url} target="_blank" rel="noreferrer">{s.title || s.nct_id || 'Protocol'}</a>
              : s.title || s.nct_id || 'Protocol'}{s.physical_page ? ` — PDF page ${s.physical_page}` : s.section ? ` — ${s.section}` : ''}
            {s.excerpt && <details><summary>Retrieved evidence</summary><p>{s.excerpt}</p></details>}
          </div>)}</div>}
        </div>)}
      </div>
      <div className="input-row">
        <input aria-label="Clinical trial question" maxLength={4000} value={input}
          onChange={e => setInput(e.target.value)} onKeyDown={e => e.key === 'Enter' && sendMessage()}
          placeholder="Ask about a clinical trial protocol..." />
        <button disabled={!connected || !input.trim() || pending.length >= 32} onClick={sendMessage}>Send</button>
      </div>
    </div>
    <div className="trace-panel">
      <h2>Live workflow monitor</h2>
      <div className="trace-window" aria-live="polite">
        {trace.map((t, i) => <div key={i} className="trace-entry">
          <small>{t.request_id?.slice(0, 8)} · {t.agent || 'Workflow'} · {t.status || t.type}
            {t.duration_ms !== undefined ? ` · ${Math.round(t.duration_ms)} ms` : ''}</small>
          <div>{t.content}</div>
        </div>)}
      </div>
    </div>
  </div>;
};

createRoot(document.getElementById('root')!).render(<App/>);
