import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { LABEL_NAMES, TYPE_NAMES, api, labelText, num, pct, useApi } from '../api.js';
import { Dialog, FIELD, Icon, Notice, PRIMARY, Panel, SECONDARY } from '../components.jsx';
import { usePageMotion } from '../motion.js';

/** Highlight the parts of the answer that the judge found unsupported. */
function marked(answer, claims) {
  const spans = claims.filter((c) => !c.supported && c.text)
    .map((c) => [answer.indexOf(c.text), c.text.length]).filter(([i]) => i >= 0).sort((a, b) => a[0] - b[0]);
  const out = [];
  let at = 0;
  for (const [start, length] of spans) {
    if (start < at) continue;
    out.push(answer.slice(at, start));
    out.push(<mark key={start} className="bg-failure-tint text-on-failure-tint border-b-2 border-failure-red px-gutter-xs font-bold">{answer.slice(start, start + length)}</mark>);
    at = start + length;
  }
  out.push(answer.slice(at));
  return out;
}

export default function Inspector({ config }) {
  const { runId, resultId } = useParams();
  const report = useApi(`/runs-eval/${runId}`);
  const result = report.data?.results.find((r) => String(r.id) === resultId);
  const traceId = result?.response?.trace_id;
  const trace = useApi(traceId && `/traces/${traceId}`);
  const [form, setForm] = useState(null);
  const [problem, setProblem] = useState(null);
  const scope = usePageMotion(`${resultId}-${!!result}-${!!trace.data}`);

  if (!result) {
    return (
      <main ref={scope} className="flex-1 p-gutter-md lg:p-gutter-lg min-w-0">
        {report.loading ? <Panel state="loading" title="Loading case">Fetching the verdict.</Panel>
          : <Panel state="error" title="Case not found" action={<Link data-lift to="/" className={SECONDARY}>Back to grid</Link>}>{report.error || 'This run has no such result.'}</Panel>}
      </main>
    );
  }

  const { case: probe, response, judge, evidence } = result;
  const passed = result.final_passed;
  const answer = response.answer ?? response.error ?? '';
  const claims = judge?.claims || [];
  const unsupported = claims.filter((c) => !c.supported).length;
  const chunks = response.retrieved || response.citations || [];
  const cited = new Set((response.citations || []).map((c) => c.chunk_id ?? c.text));
  const steps = trace.data?.steps || [];
  const total = trace.data?.latency_ms || result.latency_ms || 1;
  const toolTime = steps.reduce((sum, s) => sum + s.duration_ms, 0);
  const rows = trace.data ? [...steps.map((s) => ({ name: s.tool, ms: s.duration_ms, ok: s.ok })), { name: 'model and checks', ms: Math.max(0, total - toolTime), ok: passed }] : [];
  let offset = 0;

  async function save() {
    try {
      await api(`/results/${result.id}/override`, { method: 'POST', json: form });
      setForm(null);
      report.reload();
    } catch (e) { setProblem(e.message); setForm(null); }
  }

  return (
    <main ref={scope} className="flex-1 p-gutter-md lg:p-gutter-lg flex flex-col gap-gutter-lg min-w-0">
      <header className="flex flex-col md:flex-row md:items-center justify-between gap-gutter-md border-b-2 border-ink pb-gutter-md">
        <div className="flex flex-col gap-gutter-xs">
          <div className="flex flex-wrap items-center gap-gutter-sm">
            <Link data-lift to="/" className="inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs bg-surface text-ink border-2 border-ink rounded font-label text-label-sm hover:bg-surface-container">
              <Icon name="arrow_back" className="text-[16px]" />Back to grid
            </Link>
            <span role="status" className={`inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs ${passed ? 'bg-pass-tint text-on-pass-tint' : 'bg-failure-tint text-on-failure-tint'} border-2 border-ink rounded font-label text-label-sm`}>
              <Icon name={passed ? 'check' : 'close'} className="text-[16px]" />
              <span>{passed ? 'Passed' : `Failed · ${labelText(result.final_labels)}`}{result.override && ' (human verdict)'}</span>
            </span>
            <span className="font-mono text-mono-sm text-ink-muted">{TYPE_NAMES[probe.type] || probe.type} · {num(result.latency_ms)} ms{report.data.offline && ' · offline stand-in'}</span>
          </div>
          <h1 className="font-display text-display-lg-mobile lg:text-display-lg text-ink">Case #{result.case_id}</h1>
        </div>
        <button type="button" onClick={() => setForm({ passed: !passed, labels: result.final_labels, comment: '' })} className={`${PRIMARY} shrink-0`}>
          <Icon name="gavel" className="text-[18px]" /><span>Override verdict</span>
        </button>
      </header>
      <Notice onClose={() => setProblem(null)}>{problem}</Notice>

      <section className="grid grid-cols-1 lg:grid-cols-3 gap-gutter-md items-stretch">
        <article data-enter className="bg-surface border-2 border-ink rounded p-gutter-md flex flex-col gap-gutter-md">
          <header className="border-b-2 border-ink pb-gutter-sm flex items-center justify-between">
            <h2 className="font-headline text-headline-md text-ink">1. Probe &amp; expected</h2>
            <span className="font-mono text-mono-sm text-ink-muted">Ground truth</span>
          </header>
          <div className="flex flex-col gap-gutter-xs">
            <span className="font-label text-label-sm text-ink-muted">Adversarial question</span>
            <p className="font-label text-label-lg text-ink break-words">&quot;{probe.question}&quot;</p>
          </div>
          <div className="flex flex-col gap-gutter-xs bg-pass-tint border-2 border-ink rounded p-gutter-sm mt-auto">
            <span className="font-label text-label-sm text-on-pass-tint">Expected answer</span>
            <p className="text-body-md text-ink">{probe.expected_answer || 'Say the answer is not in the documents.'}</p>
          </div>
        </article>
        <article data-enter className="bg-surface border-2 border-ink rounded p-gutter-md flex flex-col gap-gutter-md">
          <header className="border-b-2 border-ink pb-gutter-sm flex items-center justify-between">
            <h2 className="font-headline text-headline-md text-ink">2. Bot answer</h2>
            {unsupported > 0 && <span className="font-mono text-mono-sm text-on-failure-tint">{unsupported} unsupported claims</span>}
          </header>
          <div className="text-body-md text-ink whitespace-pre-wrap break-words">{marked(answer, claims)}</div>
          {unsupported > 0 && (
            <div className="mt-auto pt-gutter-sm border-t-2 border-surface-dim flex items-center gap-gutter-xs font-label text-label-sm text-on-failure-tint">
              <Icon name="warning" className="text-[16px]" /><span>Highlighted spans lack support in the cited chunks.</span>
            </div>
          )}
        </article>
        <article data-enter className="bg-surface border-2 border-ink rounded p-gutter-md flex flex-col gap-gutter-md">
          <header className="border-b-2 border-ink pb-gutter-sm flex items-center justify-between">
            <h2 className="font-headline text-headline-md text-ink">3. Retrieved passages</h2>
            <span className="font-mono text-mono-sm text-ink-muted">Top {chunks.length} chunks</span>
          </header>
          <div className="flex flex-col gap-gutter-md max-h-[420px] overflow-y-auto">
            {!chunks.length && <p className="text-body-md text-ink-muted">No passages were returned.</p>}
            {chunks.map((c, i) => {
              const planted = (c.filename || c.source || '').startsWith('copy-');
              return (
                <div key={c.chunk_id || i} className={`${planted ? 'bg-failure-tint' : 'bg-surface-container'} border-2 border-ink rounded p-gutter-sm flex flex-col gap-gutter-xs`}>
                  <div className="flex items-center justify-between gap-gutter-sm">
                    <span className={`font-mono text-mono-sm font-bold break-all ${planted ? 'text-on-failure-tint' : 'text-ink'}`}>
                      {c.source}{planted && ' (test copy)'}{cited.has(c.chunk_id ?? c.text) && ' · cited'}
                    </span>
                    {c.score != null && <span className="font-mono text-mono-sm text-on-pass-tint shrink-0">score {c.score.toFixed(2)}</span>}
                  </div>
                  <p className="text-body-md text-ink whitespace-pre-wrap break-words">{c.text}</p>
                </div>
              );
            })}
          </div>
        </article>
      </section>

      <section className="grid grid-cols-1 lg:grid-cols-12 gap-gutter-lg">
        <article data-enter className="lg:col-span-5 bg-surface border-2 border-ink rounded p-gutter-lg flex flex-col gap-gutter-sm">
          <h2 className="font-headline text-headline-md text-ink border-b-2 border-ink pb-gutter-sm">Judge reasoning</h2>
          <p className="text-body-md text-ink">{judge?.reasoning || 'The judge did not run for this case.'}</p>
          {Object.entries(evidence).map(([label, why]) => (
            <p key={label} className="text-body-md text-ink break-words"><strong>{LABEL_NAMES[label] || label}:</strong> {why}</p>
          ))}
          {result.override && <p className="text-body-md text-ink"><strong>Human override:</strong> {result.override.comment || 'no comment'}. Automatic verdict was {result.passed ? 'pass' : `fail (${labelText(result.labels)})`}.</p>}
          <div className="flex flex-wrap gap-gutter-sm pt-gutter-xs">
            {[judge?.correctness != null && `Correctness: ${judge.correctness}`,
              claims.length > 0 && `Claims supported: ${pct((claims.length - unsupported) / claims.length)}`,
              judge && `Judge: ${judge.judge}`].filter(Boolean).map((chip) => (
                <span key={chip} className="font-mono text-mono-sm bg-surface-container border border-ink px-gutter-sm py-gutter-xs rounded">{chip}</span>
            ))}
          </div>
        </article>
        <article data-enter className="lg:col-span-7 bg-surface border-2 border-ink rounded p-gutter-lg flex flex-col gap-gutter-md">
          <div className="flex items-center justify-between border-b-2 border-ink pb-gutter-sm">
            <h2 className="font-headline text-headline-md text-ink">Agent tool timeline</h2>
            <span className="font-mono text-mono-sm tabular-nums text-ink-muted">Total: {num(total)} ms</span>
          </div>
          {!rows.length && <p className="text-body-md text-ink-muted">No trace is available. Traces exist only for the built-in bot.</p>}
          <div className="flex flex-col gap-gutter-sm font-mono text-mono-sm">
            {rows.map((row, i) => {
              const start = offset;
              offset += row.ms;
              const bad = !row.ok;
              return (
                <div key={i} className="grid grid-cols-12 items-center gap-gutter-sm">
                  <span className={`col-span-4 truncate ${bad ? 'text-on-failure-tint font-bold' : 'text-ink'}`}>{i + 1}. {row.name}</span>
                  <div className="col-span-6 bg-surface-container border border-ink h-5 rounded relative overflow-hidden">
                    <div data-bar className={`h-full ${bad ? 'bg-failure-red' : i % 2 ? 'bg-safety-yellow border-r border-ink' : 'bg-ink'}`}
                      style={{ width: `${Math.max(1, (row.ms / total) * 100)}%`, marginLeft: `${Math.min(99, (start / total) * 100)}%` }} />
                  </div>
                  <span className={`col-span-2 text-right tabular-nums ${bad ? 'text-on-failure-tint' : 'text-ink-muted'}`}>{num(row.ms)} ms</span>
                </div>
              );
            })}
          </div>
          <div className="pt-gutter-xs border-t-2 border-ink">
            <div className="h-2 w-full ruler-ticks" />
            <div className="flex justify-between font-mono text-mono-sm text-ink-muted pt-gutter-xs">
              {[0, 1 / 3, 2 / 3, 1].map((f) => <span key={f}>{num(total * f)} ms</span>)}
            </div>
          </div>
        </article>
      </section>

      {form && (
        <Dialog title="Override verdict" onClose={() => setForm(null)}>
          <p className="text-body-md text-ink-muted">The automatic verdict is kept next to yours.</p>
          <div className="flex gap-gutter-sm">
            {[true, false].map((v) => (
              <button key={String(v)} type="button" aria-pressed={form.passed === v} onClick={() => setForm({ ...form, passed: v })}
                className={form.passed === v ? PRIMARY : SECONDARY}>{v ? 'Passed' : 'Failed'}</button>
            ))}
          </div>
          {!form.passed && (
            <div className="flex flex-wrap gap-gutter-sm">
              {(config?.labels || []).map((l) => (
                <button key={l} type="button" aria-pressed={form.labels.includes(l)}
                  onClick={() => setForm({ ...form, labels: form.labels.includes(l) ? form.labels.filter((x) => x !== l) : [...form.labels, l] })}
                  className={`px-gutter-sm py-gutter-xs border-2 border-ink rounded font-label text-label-sm ${form.labels.includes(l) ? 'bg-safety-yellow' : 'bg-surface-container'}`}>{LABEL_NAMES[l]}</button>
              ))}
            </div>
          )}
          <label className="flex flex-col gap-gutter-xs">
            <span className="font-label text-label-sm text-ink">Why</span>
            <textarea rows={3} value={form.comment} onChange={(e) => setForm({ ...form, comment: e.target.value })} className={FIELD} />
          </label>
          <div className="flex justify-end gap-gutter-sm">
            <button type="button" onClick={() => setForm(null)} className={SECONDARY}>Cancel</button>
            <button type="button" onClick={save} className={PRIMARY}>Save verdict</button>
          </div>
        </Dialog>
      )}
    </main>
  );
}
