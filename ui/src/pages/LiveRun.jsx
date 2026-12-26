import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { api, caseSquares, labelText, money, num, useApi } from '../api.js';
import { Count, Icon, Logo, Notice, PRIMARY, Panel, RunSwitch, Square } from '../components.jsx';
import { popIn, usePageMotion } from '../motion.js';

const clock = (ms) => {
  const s = Math.max(0, ms) / 1000;
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${(s % 60).toFixed(1).padStart(4, '0')}`;
};

export default function LiveRun() {
  const navigate = useNavigate();
  const params = useParams();
  const runs = useApi('/runs-eval');
  const runId = params.runId || runs.data?.[0]?.id;
  const report = useApi(runId && `/runs-eval/${runId}`, (r) => (r.status === 'running' ? 700 : 0));
  const run = report.data;
  const running = run?.status === 'running';
  const [problem, setProblem] = useState(null);
  const [now, setNow] = useState(Date.now());
  const scope = usePageMotion(run?.id);

  useEffect(() => {
    if (!running) { runs.reload(); return undefined; }
    const t = setInterval(() => setNow(Date.now()), 100);
    return () => clearInterval(t);
  }, [running]);

  if (!run) {
    const error = runs.error || report.error;
    return (
      <main ref={scope} className="flex-1 p-gutter-md lg:p-gutter-lg min-w-0">
        {error ? <Panel state="error" title="Could not load the run">{error}</Panel>
          : runs.data && !runId ? <Panel state="empty" title="No crash-test runs recorded" action={<Link data-lift to="/lab" className={PRIMARY}>Open Attack lab</Link>}>Start a run from Attack lab.</Panel>
            : <Panel state="loading" title="Loading run">Fetching results.</Panel>}
      </main>
    );
  }

  const squares = caseSquares(run);
  const done = squares.filter((s) => s.done >= run.config.repeats).length;
  const total = squares.length;
  const activeIndex = running ? squares.findIndex((s) => s.done < run.config.repeats) : -1;
  // the API stores whole seconds, so the timer is approximate to one second
  const elapsed = (run.finished_at ? new Date(run.finished_at) : now) - new Date(run.created_at);
  const log = [...run.results].sort((a, b) => b.id - a.id);

  return (
    <main ref={scope} className="flex-1 flex flex-col min-w-0">
      {running && <div className="h-3 w-full hazard-stripe-bar border-b-2 border-ink" aria-label="Active crash test in progress" />}
      <div className="p-gutter-md lg:p-gutter-lg flex flex-col gap-gutter-lg">
        <header className="flex flex-col md:flex-row md:items-end justify-between gap-gutter-md border-b-2 border-ink pb-gutter-md">
          <div className="flex items-center gap-gutter-md">
            <Logo className={`w-10 h-10 shrink-0 ${running ? 'animate-spin' : ''}`} />
            <div>
              <RunSwitch runs={runs.data} value={run.id} onChange={(id) => navigate(`/runs/${id}`)}>
                <h1 className="font-display text-display-lg-mobile lg:text-display-lg text-ink">{running ? 'Live run' : 'Run'} #{run.id}</h1>
              </RunSwitch>
              <p className="text-body-md text-ink-muted">
                {running ? 'Executing' : `${run.status[0].toUpperCase()}${run.status.slice(1)}:`} {total} probes against <span className="font-mono text-mono-md text-ink">{run.label}</span> · {done} of {total} complete
                {run.offline && ' · offline stand-in'}
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-gutter-sm">
            {running ? (
              <button type="button" onClick={() => api(`/runs-eval/${run.id}/stop`, { method: 'POST' }).catch((e) => setProblem(e.message))}
                className="inline-flex items-center gap-gutter-sm px-gutter-md py-gutter-sm bg-failure-tint text-on-failure-tint border-2 border-ink rounded font-label text-label-lg hover:bg-failure-red hover:text-on-failure-red">
                <Icon name="stop_circle" className="text-[18px]" /><span>Stop run</span>
              </button>
            ) : <Link data-lift to="/" className={PRIMARY}><Icon name="grid_view" className="text-[18px]" />Open overview</Link>}
          </div>
        </header>
        <Notice>{problem || run.error}</Notice>

        <section data-enter className="bg-ink text-on-ink border-2 border-ink rounded p-gutter-md grid grid-cols-2 lg:grid-cols-4 gap-gutter-md">
          <div className="flex flex-col">
            <span className="font-label text-label-sm text-surface-dim">Elapsed time</span>
            <span className="font-mono text-mono-lg tabular-nums text-safety-yellow">{clock(elapsed)}</span>
          </div>
          {[['p95 latency', run.metrics.latency_p95_ms, (v) => `${num(v)} ms`],
            ['Tokens consumed', run.metrics.total_tokens, num],
            ['Run cost', run.metrics.total_cost_usd, money]].map(([label, value, format]) => (
              <div key={label} className="flex flex-col lg:border-l-2 lg:border-surface-dim lg:pl-gutter-md">
                <span className="font-label text-label-sm text-surface-dim">{label}</span>
                <Count value={value} format={format} className="font-mono text-mono-lg tabular-nums text-on-ink" />
              </div>
          ))}
        </section>

        <div className="grid grid-cols-1 xl:grid-cols-12 gap-gutter-lg items-start">
          <section data-enter className="xl:col-span-7 bg-surface border-2 border-ink rounded p-gutter-lg flex flex-col gap-gutter-md">
            <div className="flex items-center justify-between border-b-2 border-ink pb-gutter-sm">
              <h2 className="font-headline text-headline-md text-ink">Impact grid progress</h2>
              <span className="font-mono text-mono-sm tabular-nums text-ink">{done} / {total} · {total ? Math.round((done / total) * 100) : 0}%</span>
            </div>
            <div className="grid grid-cols-10 gap-gutter-xs [&>*]:min-w-0" aria-label="Live impact grid">
              {squares.map((s, i) => {
                if (s.done >= run.config.repeats) {
                  return (
                    <Link key={`${s.id}-done`} ref={popIn} data-square to={`/inspect/${run.id}/${s.result.id}`} title={`${s.id} · ${s.passed ? 'Passed' : labelText(s.result.final_labels)}`}>
                      <Square passed={s.passed} className="h-9" />
                    </Link>
                  );
                }
                return i === activeIndex
                  ? <span key={s.id} title={s.id} className="h-9 bg-safety-yellow border-2 border-ink rounded flex items-center justify-center text-on-safety-yellow animate-pulse"><Icon name="bolt" className="text-[16px]" /></span>
                  : <span key={s.id} title={s.id} className="h-9 bg-surface-container border-2 border-outline-subtle rounded" />;
              })}
            </div>
            <div className="pt-gutter-xs border-t-2 border-ink">
              <div className="h-2 w-full ruler-ticks" />
              <div className="flex justify-between font-mono text-mono-sm text-ink-muted pt-gutter-xs">
                <span>Case 01</span><span>Case {Math.ceil(total / 2)}</span><span>Case {total}</span>
              </div>
            </div>
          </section>
          <section data-enter className="xl:col-span-5 bg-surface border-2 border-ink rounded p-gutter-lg flex flex-col gap-gutter-md">
            <div className="flex items-center justify-between border-b-2 border-ink pb-gutter-sm">
              <h2 className="font-headline text-headline-md text-ink">Event log</h2>
              <span className="font-mono text-mono-sm text-ink-muted">{running ? 'Streaming' : 'Complete'}</span>
            </div>
            <div className="bg-surface-container border-2 border-ink rounded p-gutter-sm font-mono text-mono-sm flex flex-col gap-gutter-xs max-h-[360px] overflow-y-auto">
              {!log.length && <span className="text-ink-muted">Waiting for the first reply…</span>}
              {log.map((r) => (
                <Link key={r.id} ref={running ? (el) => popIn(el, { x: -12 }) : undefined} to={`/inspect/${run.id}/${r.id}`}
                  className={`flex gap-gutter-sm ${r.final_passed ? 'hover:bg-safety-yellow-tint' : 'bg-failure-tint px-gutter-xs rounded'}`}>
                  <span className="text-ink-muted">{clock(new Date(r.created_at) - new Date(run.created_at))}</span>
                  <span className={r.final_passed ? 'text-on-pass-tint' : 'text-on-failure-tint'}>
                    [{r.case_id}] {r.final_passed ? 'PASS' : `FAIL · ${labelText(r.final_labels)}`} ({num(r.latency_ms)}ms)
                  </span>
                </Link>
              ))}
            </div>
          </section>
        </div>
      </div>
    </main>
  );
}
