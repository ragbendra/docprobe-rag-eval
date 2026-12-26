import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { TYPE_NAMES, ago, api, caseSquares, labelText, pct, useApi } from '../api.js';
import { Count, Icon, Notice, PRIMARY, Panel, RunSwitch, SECONDARY, Square } from '../components.jsx';
import { usePageMotion } from '../motion.js';

const STATES = ['ready', 'loading', 'empty', 'error'];
const SWITCH = 'px-gutter-sm py-gutter-xs rounded font-label text-label-sm';

export default function Overview({ config, subject }) {
  const navigate = useNavigate();
  const [chosen, setChosen] = useState(null);
  const [preview, setPreview] = useState(null); // the design's state inspector
  const [problem, setProblem] = useState(null);
  const runs = useApi('/runs-eval', (rs) => (rs.some((r) => r.status === 'running') ? 1500 : 0));
  const runId = chosen || runs.data?.[0]?.id;
  const report = useApi(runId && `/runs-eval/${runId}`, (r) => (r.status === 'running' ? 1000 : 0));
  const run = report.data;

  const actual = runs.error || report.error ? 'error' : runs.loading || (runId && !run) ? 'loading' : !run ? 'empty' : 'ready';
  const state = preview || actual;
  const scope = usePageMotion(`${state}-${run?.id}`);

  const squares = run ? caseSquares(run).filter((s) => s.done) : [];
  const failed = squares.filter((s) => !s.passed);
  const groups = Object.entries(Object.groupBy(squares, (s) => s.type))
    .map(([type, list]) => ({ type, list, fails: list.filter((s) => !s.passed).length }))
    .sort((a, b) => b.fails - a.fails);
  const rate = squares.length ? (squares.length - failed.length) / squares.length : 0;
  const topLabels = Object.entries(run?.metrics.labels || {}).sort((a, b) => b[1] - a[1]).slice(0, 2);

  async function attack() {
    try {
      const { id } = await api('/runs-eval', { method: 'POST', json: {} });
      navigate(`/runs/${id}`);
    } catch (e) { setProblem(e.message); }
  }

  return (
    <main ref={scope} className="flex-1 p-gutter-md lg:p-gutter-lg flex flex-col gap-gutter-lg min-w-0">
      <header className="flex flex-col md:flex-row md:items-end justify-between gap-gutter-md border-b-2 border-ink pb-gutter-md">
        <div className="flex flex-col gap-gutter-xs">
          <div className="flex flex-wrap items-center gap-gutter-sm">
            <h1 className="font-display text-display-lg-mobile lg:text-display-lg text-ink text-balance">Crash-test overview</h1>
            {run && (
              <RunSwitch runs={runs.data} value={runId} onChange={setChosen}>
                <span className="px-gutter-sm py-gutter-xs bg-surface border-2 border-ink rounded font-mono text-mono-sm text-ink">
                  Run #{run.id} · {ago(run.created_at)}
                </span>
              </RunSwitch>
            )}
          </div>
          <p className="text-body-md text-ink-muted max-w-prose text-pretty">
            Adversarial impact telemetry for <span className="font-mono text-mono-md text-ink">{run?.label || subject.name}</span> against the indexed documents.
            {run?.offline && ' Offline stand-in results check the pipeline; they do not measure a real model.'}
          </p>
        </div>
        <div className="flex flex-wrap md:flex-nowrap md:shrink-0 items-center gap-gutter-sm">
          <div className="inline-flex border-2 border-ink rounded bg-surface p-gutter-xs gap-gutter-xs" role="group" aria-label="View state">
            {STATES.map((s) => (
              <button key={s} type="button" onClick={() => setPreview(s === actual ? null : s)}
                className={`${SWITCH} ${state === s ? 'bg-safety-yellow text-on-safety-yellow border border-ink' : 'text-ink hover:bg-surface-container'}`}>
                {s[0].toUpperCase() + s.slice(1)}
              </button>
            ))}
          </div>
          <button type="button" onClick={attack} className={PRIMARY}>
            <Icon name="bolt" className="text-[18px]" /><span>Run attack</span>
          </button>
        </div>
      </header>
      <Notice onClose={() => setProblem(null)}>{problem}</Notice>

      {state === 'ready' && run && (
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-gutter-lg items-start">
          <section data-enter className="xl:col-span-8 bg-surface border-2 border-ink rounded p-gutter-lg flex flex-col gap-gutter-md">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-gutter-sm border-b-2 border-ink pb-gutter-sm">
              <div>
                <h2 className="font-headline text-headline-md text-ink">Impact grid</h2>
                <p className="text-body-md text-ink-muted">One square per test case, grouped by attack type. Click any square to open the failure inspector.</p>
              </div>
              <div className="flex items-center gap-gutter-md shrink-0">
                <span className="inline-flex items-center gap-gutter-xs font-label text-label-sm text-ink">
                  <Square passed className="w-4 h-4" size="text-[12px]" />Passed ({squares.length - failed.length})
                </span>
                <span className="inline-flex items-center gap-gutter-xs font-label text-label-sm text-ink">
                  <Square className="w-4 h-4" size="text-[12px]" />Failed ({failed.length})
                </span>
              </div>
            </div>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-gutter-md">
              {groups.map(({ type, list, fails }) => (
                <div key={type} className="bg-surface-container border-2 border-ink rounded p-gutter-md flex flex-col gap-gutter-sm">
                  <div className="flex items-center justify-between">
                    <span className="font-title text-title-md text-ink">{TYPE_NAMES[type] || type}</span>
                    <span className={`font-mono text-mono-sm px-gutter-xs border border-ink rounded ${fails ? 'text-on-failure-tint bg-failure-tint' : 'text-on-pass-tint bg-pass-tint'}`}>
                      {fails}/{list.length} fail
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-gutter-xs">
                    {list.map((s) => (
                      <Link key={s.id} data-square to={`/inspect/${run.id}/${s.result.id}`}
                        title={`${s.id} · ${s.passed ? 'Passed' : `Failed: ${labelText(s.result.final_labels)}`}`}
                        className={`w-8 h-8 ${s.passed ? 'bg-pass-green text-on-pass-green' : 'bg-failure-red hatch-fail text-on-failure-red'} border-2 border-ink rounded inline-flex items-center justify-center hover:ring-2 hover:ring-safety-yellow`}>
                        <Icon name={s.passed ? 'check' : 'close'} className="text-[16px]" />
                      </Link>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </section>
          <aside className="xl:col-span-4 flex flex-col gap-gutter-lg">
            <section data-enter className="bg-ink text-on-ink border-2 border-ink rounded p-gutter-lg flex flex-col gap-gutter-md">
              <div className="flex items-center justify-between border-b-2 border-safety-yellow pb-gutter-sm">
                <h2 className="font-headline text-headline-md text-on-ink">Survival rate</h2>
                <Icon name="verified" className="text-pass-green text-[22px]" />
              </div>
              <div className="flex items-center justify-between gap-gutter-md">
                <Count value={rate} format={pct} className="font-display text-display-lg-mobile lg:text-display-lg tabular-nums text-safety-yellow" />
                <span className="font-mono text-mono-md tabular-nums text-on-ink">{squares.length - failed.length} / {squares.length} passed</span>
              </div>
              <div className="w-full h-4 bg-surface-dim border-2 border-on-ink rounded overflow-hidden flex">
                <div data-bar className="h-full bg-pass-green" style={{ width: `${rate * 100}%` }} />
                <div data-bar className="h-full bg-failure-red hatch-fail" style={{ width: `${(1 - rate) * 100}%` }} />
              </div>
              <p className="text-body-md text-surface-dim">
                {failed.length === 0 ? 'No probe broke the bot in this run.'
                  : `${failed.length} probes failed. Most common: ${topLabels.map(([l, n]) => `${labelText([l]).toLowerCase()} (${n})`).join(', ') || 'wrong answer'}.`}
              </p>
            </section>
            <section data-enter className="bg-surface border-2 border-ink rounded p-gutter-lg flex flex-col gap-gutter-md">
              <div className="flex items-center justify-between border-b-2 border-ink pb-gutter-sm">
                <h2 className="font-headline text-headline-md text-ink">Failures by type</h2>
                <span className="font-mono text-mono-sm text-ink-muted">{failed.length} total</span>
              </div>
              <div className="flex flex-col gap-gutter-md">
                {groups.filter((g) => g.fails).map((g, i) => (
                  <div key={g.type} className="flex flex-col gap-gutter-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-label text-label-sm text-ink">{i + 1}. {TYPE_NAMES[g.type] || g.type}</span>
                      <span className="font-mono text-mono-sm tabular-nums text-on-failure-tint">{g.fails} {g.fails === 1 ? 'fail' : 'fails'}</span>
                    </div>
                    <div className="w-full h-5 bg-surface-container border-2 border-ink rounded relative">
                      <div data-bar className="h-full bg-failure-red hatch-fail border-r-2 border-ink" style={{ width: `${(g.fails / g.list.length) * 100}%` }} />
                    </div>
                  </div>
                ))}
              </div>
              <div className="pt-gutter-xs border-t-2 border-ink">
                <div className="h-2 w-full ruler-ticks" />
                <div className="flex justify-between font-mono text-mono-sm text-ink-muted pt-gutter-xs">
                  <span>0%</span><span>25%</span><span>50%</span><span>75%</span><span>100%</span>
                </div>
              </div>
            </section>
          </aside>
        </div>
      )}
      {state === 'loading' && (
        <Panel state="loading" title="Loading impact grid telemetry" action={<Link data-lift to="/runs" className={SECONDARY}>View live run log</Link>}>
          Aggregating judge verdicts and retrieval traces{runId ? ` from Run #${runId}` : ''}.
        </Panel>
      )}
      {state === 'empty' && (
        <Panel state="empty" title="No crash-test runs recorded" action={<Link data-lift to="/lab" className={PRIMARY}>Open Attack lab</Link>}>
          Build an adversarial test suite from your documents in Attack lab, or press Run attack, to populate the impact grid.
        </Panel>
      )}
      {state === 'error' && (
        <Panel state="error" title="Could not reach target bot telemetry" action={(
          <div className="flex items-center gap-gutter-sm">
            <Link data-lift to="/lab" className={PRIMARY}>Check bot URL</Link>
            <button type="button" onClick={() => { setPreview(null); runs.reload(); report.reload(); }} className={SECONDARY}>Retry connection</button>
          </div>
        )}>
          {runs.error || report.error || `Preview of the error state. ${config?.target_url || 'The bot'} is not currently reporting a problem.`}
        </Panel>
      )}
    </main>
  );
}
