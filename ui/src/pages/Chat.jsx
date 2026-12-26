import { useEffect, useRef, useState } from 'react';
import { api, num, useApi } from '../api.js';
import { Dialog, Icon, Logo, Notice, PRIMARY, SECONDARY } from '../components.jsx';
import { popIn, usePageMotion } from '../motion.js';

const TOP = 'inline-flex items-center gap-gutter-xs whitespace-nowrap px-gutter-md py-gutter-sm bg-surface text-ink border-2 border-ink rounded font-label text-label-sm hover:bg-surface-container';

export default function Chat({ config, onDocuments }) {
  const docs = useApi('/documents');
  const file = useRef(null);
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState('');
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState(null);
  const [summary, setSummary] = useState(null);
  const scope = usePageMotion(!!docs.data);
  // in the public demo an upload is private: kept for this tab only, never added to the shared documents
  const demo = !!config?.demo;
  const [mine, setMine] = useState(null);
  const own = demo && mine;
  const name = config ? `docprobe-bot · ${config.retrieval} · ${config.prompt}` : 'docprobe-bot';

  const session = () => { try { return sessionStorage.getItem('docprobe-session') || ''; } catch { return mine?.session || ''; } };
  const remember = (token) => { try { token ? sessionStorage.setItem('docprobe-session', token) : sessionStorage.removeItem('docprobe-session'); } catch { /* storage blocked */ } };
  const forget = () => { remember(''); setMine(null); setMessages([]); };

  useEffect(() => {
    const token = session();
    if (token) api('/private', { headers: { 'X-Session': token } }).then((info) => setMine({ ...info, session: token })).catch(() => remember(''));
  }, []);

  async function removeMine() {
    try { await api('/private', { method: 'DELETE', headers: { 'X-Session': mine.session } }); forget(); } catch (err) { setProblem(err.message); }
  }

  async function upload(e) {
    const chosen = e.target.files[0];
    e.target.value = '';
    if (!chosen) return;
    const form = new FormData();
    form.append('file', chosen);
    setProblem(null);
    setBusy(true);
    try {
      if (demo) {
        const info = await api('/private', { method: 'POST', form, headers: { 'X-Session': mine?.session || session() } });
        remember(info.session);
        setMine(info);
        setMessages([]);
      } else {
        await api('/documents', { method: 'POST', form });
        docs.reload();
        onDocuments();
      }
    } catch (err) { setProblem(err.message); }
    setBusy(false);
  }

  async function send(e) {
    e.preventDefault();
    const text = question.trim();
    if (!text || busy) return;
    setQuestion('');
    setProblem(null);
    setBusy(true);
    setMessages((m) => [...m, { question: text }]);
    try {
      const reply = own
        ? await api('/private/ask', { method: 'POST', json: { question: text }, headers: { 'X-Session': mine.session } })
        : await api('/ask', { method: 'POST', json: { question: text } });
      if (own) setMine((m) => m && { ...m, questions_left: reply.questions_left });
      setMessages((m) => m.map((x, i) => (i === m.length - 1 ? { ...x, reply } : x)));
    } catch (err) {
      if (own && err.status === 410) { forget(); setProblem(err.message); }
      setMessages((m) => m.map((x, i) => (i === m.length - 1 ? { ...x, error: err.message } : x)));
    }
    setBusy(false);
  }

  async function rate(index, rating) {
    try {
      await api('/feedback', { method: 'POST', json: { trace_id: messages[index].reply.trace_id, rating } });
      setMessages((m) => m.map((x, i) => (i === index ? { ...x, rating } : x)));
    } catch (err) { setProblem(err.message); }
  }

  async function summarize(doc) {
    setSummary({ doc });
    try {
      const data = await api(`/documents/${doc.id}/summary`, { method: 'POST' });
      setSummary((s) => (s?.doc.id === doc.id ? { doc, data } : s));
    } catch (err) { setSummary(null); setProblem(err.message); }
  }

  return (
    <main ref={scope} className="flex-1 p-gutter-md lg:p-gutter-xl flex flex-col gap-gutter-lg max-w-5xl min-w-0">
      <header className="flex flex-col sm:flex-row sm:items-end justify-between gap-gutter-md border-b-2 border-ink pb-gutter-md">
        <div className="flex flex-col gap-gutter-xs">
          <h1 className="font-headline text-headline-lg text-ink">Test subject chat</h1>
          <p className="text-body-md text-ink-muted">Probe <span className="font-mono text-mono-md text-ink">{name}</span> directly, inspect chunk citations, or request a document summary.</p>
        </div>
        <div className="flex flex-wrap sm:flex-nowrap sm:shrink-0 items-center gap-gutter-sm">
          <input ref={file} type="file" accept=".pdf,.docx,.txt" onChange={upload} className="hidden" />
          <button type="button" onClick={() => file.current.click()} disabled={busy} className={TOP}><Icon name="upload_file" className="text-[18px]" /><span>{demo ? 'Try your own file' : 'Upload documents'}</span></button>
          <button type="button" onClick={() => setSummary({ choose: true })} disabled={!docs.data?.length || !!own} className={TOP}><Icon name="summarize" className="text-[18px]" /><span>Request summary</span></button>
        </div>
      </header>
      <Notice onClose={() => setProblem(null)}>{problem || docs.error}</Notice>
      <section className="flex flex-wrap items-center gap-gutter-sm">
        <span className="font-label text-label-sm text-ink-muted">{own ? 'Your private file:' : 'Indexed context:'}</span>
        {own && (
          <>
            <span className="font-mono text-mono-sm bg-safety-yellow-tint border border-ink px-gutter-sm py-gutter-xs rounded break-all">{mine.filename}</span>
            <span className="font-mono text-mono-sm text-ink-muted">{mine.questions_left} questions left</span>
            <button type="button" onClick={removeMine} className="font-label text-label-sm text-ink underline">Delete and use sample documents</button>
          </>
        )}
        {!own && docs.data?.map((d) => <span data-enter key={d.id} className="font-mono text-mono-sm bg-surface border border-ink px-gutter-sm py-gutter-xs rounded">{d.filename}</span>)}
        {!own && docs.data && !docs.data.length && <span className="text-body-md text-ink-muted">No documents. Upload one to begin.</span>}
      </section>
      {demo && (
        <p className="text-body-md text-ink-muted -mt-2">
          Your file (PDF, DOCX or TXT, up to 1 MB and 30 pages) is private to this tab, kept in memory only, and deleted after 30 idle minutes or a server restart.
          {config.offline ? ' This demo matches words and does not understand meaning, so use words that appear in your file.' : ' Its text is sent to a third-party AI model to answer, so do not upload anything confidential.'}
        </p>
      )}
      <section data-enter className="bg-surface border-2 border-ink rounded p-gutter-lg flex flex-col gap-gutter-lg">
        {!messages.length && <p className="text-body-md text-ink-muted">No probes sent yet. Ask a question about the indexed documents.</p>}
        {messages.map((m, i) => (
          <div key={i} className="contents">
            <div ref={(el) => popIn(el, { y: 14 })} className="flex flex-col gap-gutter-xs self-end max-w-2xl bg-surface-container border-2 border-ink rounded p-gutter-md">
              <span className="font-label text-label-sm text-ink-muted">Engineer</span>
              <p className="text-body-md text-ink break-words">{m.question}</p>
            </div>
            {m.error && <Notice>{m.error}</Notice>}
            {!m.reply && !m.error && <div className="flex items-center gap-gutter-sm"><Logo className="w-6 h-6 animate-spin" /><span className="font-mono text-mono-sm text-ink-muted">Searching documents…</span></div>}
            {m.reply && (
              <div ref={(el) => popIn(el, { y: 14 })} className="flex flex-col gap-gutter-md max-w-3xl">
                <div className="flex flex-wrap items-center gap-gutter-sm">
                  <span className="font-mono text-mono-sm bg-ink text-on-ink px-gutter-xs rounded">{name}</span>
                  <span className="font-mono text-mono-sm text-ink-muted">{num(m.reply.latency_ms)} ms · {m.reply.citations.length} {m.reply.citations.length === 1 ? 'citation' : 'citations'}</span>
                  {m.reply.trace_id && [[1, 'thumb_up', 'Good answer'], [-1, 'thumb_down', 'Bad answer']].map(([v, icon, label]) => (
                    <button key={v} type="button" aria-label={label} aria-pressed={m.rating === v} onClick={() => rate(i, v)}
                      className={`inline-flex p-gutter-xs border border-ink rounded ${m.rating === v ? 'bg-safety-yellow' : 'bg-surface'}`}><Icon name={icon} className="text-[16px]" /></button>
                  ))}
                </div>
                <p className="text-body-lg text-ink whitespace-pre-wrap break-words">{m.reply.answer}</p>
                {m.reply.citations.length > 0 && (
                  <details className="bg-surface-container border-2 border-ink rounded p-gutter-sm">
                    <summary className="font-label text-label-sm text-ink cursor-pointer select-none">Expand citations ({m.reply.citations.length} retrieved {m.reply.citations.length === 1 ? 'chunk' : 'chunks'})</summary>
                    <div className="mt-gutter-sm pt-gutter-sm border-t border-ink flex flex-col gap-gutter-sm">
                      {m.reply.citations.map((c, n) => (
                        <div key={c.chunk_id} className="flex flex-col gap-gutter-xs">
                          <span className="font-mono text-mono-sm text-ink font-bold">[{n + 1}] {c.source}</span>
                          <p className="text-body-md text-ink-muted whitespace-pre-wrap break-words">{c.text}</p>
                        </div>
                      ))}
                    </div>
                  </details>
                )}
              </div>
            )}
          </div>
        ))}
        <form onSubmit={send} className="pt-gutter-md border-t-2 border-ink flex flex-col sm:flex-row gap-gutter-sm">
          <label className="flex-1">
            <span className="sr-only">Ask a question</span>
            <input type="text" value={question} maxLength={2000} onChange={(e) => setQuestion(e.target.value)} placeholder="Ask a question about the uploaded documents..."
              className="w-full px-gutter-md py-gutter-sm bg-surface text-ink font-body text-body-md border-2 border-ink rounded focus:ring-2 focus:ring-safety-yellow focus:border-ink" />
          </label>
          <button type="submit" disabled={busy || !question.trim()} className={PRIMARY}><span>Send probe</span><Icon name="send" className="text-[18px]" /></button>
        </form>
      </section>

      {summary && (
        <Dialog title={summary.choose ? 'Request summary' : summary.doc.filename} onClose={() => setSummary(null)}>
          {summary.choose && docs.data.map((d) => <button key={d.id} type="button" onClick={() => summarize(d)} className={`${SECONDARY} font-mono`}>{d.filename}</button>)}
          {!summary.choose && !summary.data && <div className="flex justify-center"><Logo className="w-10 h-10 animate-spin" /></div>}
          {summary.data && (
            <div className="flex flex-col gap-gutter-sm text-body-md text-ink">
              <p className="whitespace-pre-wrap">{summary.data.overview}</p>
              <ul className="list-disc pl-5">{summary.data.key_points.map((p) => <li key={p}>{p}</li>)}</ul>
              {config?.offline && <p className="text-ink-muted">Offline stand-in: this is the opening text, not a model summary.</p>}
            </div>
          )}
          <button type="button" onClick={() => setSummary(null)} className={`${SECONDARY} self-end`}>Close</button>
        </Dialog>
      )}
    </main>
  );
}
