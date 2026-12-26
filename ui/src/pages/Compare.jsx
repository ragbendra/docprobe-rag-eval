import { useState } from 'react';
import { Link } from 'react-router-dom';
import { TYPE_NAMES, labelText, money, num, useApi } from '../api.js';
import { Count, Icon, PRIMARY, Panel, RunSwitch, Square } from '../components.jsx';
import { usePageMotion } from '../motion.js';

const signed = (v, format) => (v == null ? 'n/a' : `${v > 0 ? '+' : v < 0 ? '-' : ''}${format(Math.abs(v))}`);

export default function Compare() {
  const runs = useApi('/runs-eval');
  const [pick, setPick] = useState({});
  const finished = (runs.data || []).filter((r) => r.status !== 'running');
  const a = pick.a || finished[1]?.id;
  const b = pick.b || finished[0]?.id;
  const compare = useApi(a && b && `/compare?a=${a}&b=${b}`);
  const data = compare.data;
  const scope = usePageMotion(`${a}-${b}-${!!data}`);

  if (!data) {
    const error = runs.error || compare.error;
    return (
      <main ref={scope} className="flex-1 p-gutter-md lg:p-gutter-lg min-w-0">
        {error ? <Panel state="error" title="Could not compare runs">{error}</Panel>
          : runs.data && finished.length < 2 ? <Panel state="empty" title="Two runs are needed" action={<Link data-lift to="/lab" className={PRIMARY}>Open Attack lab</Link>}>Run the same cases against two bot versions, for example by adding ?retrieval=hybrid to the bot URL.</Panel>
            : <Panel state="loading" title="Comparing runs">Matching shared cases.</Panel>}
      </main>
    );
  }

  const m = data.metrics;
  const side = (key, run, name) => {
    const ids = Object.keys(run.cases_passed);
    const passed = ids.filter((id) => run.cases_passed[id]).length;
    const better = key === 'b' && m.survival_rate.delta > 0;
    return (
      <article data-enter className="bg-surface border-2 border-ink rounded p-gutter-lg flex flex-col gap-gutter-md">
        <header className="flex items-center justify-between border-b-2 border-ink pb-gutter-sm">
          <div className="flex flex-col items-start">
            <RunSwitch runs={finished} value={run.id} label={`Choose ${name}`} onChange={(v) => setPick(key === 'a' ? { a: v, b } : { a, b: v })}>
              <h2 className="font-headline text-headline-md text-ink">{name} · {run.label}</h2>
            </RunSwitch>
            <span className={`font-mono text-mono-sm ${better ? 'text-on-pass-tint font-bold' : 'text-ink-muted'}`}>
              {passed} / {ids.length} passed{ids.length ? ` · ${((passed / ids.length) * 100).toFixed(1)}%` : ''}
            </span>
          </div>
          <span className={`font-mono text-mono-sm ${key === 'b' ? 'bg-safety-yellow' : 'bg-surface-container'} border border-ink px-gutter-sm py-gutter-xs rounded`}>{num(m.latency_p95_ms[key])} ms p95</span>
        </header>
        <div className="grid grid-cols-10 gap-gutter-xs" aria-label={`${name} impact grid`}>
          {ids.map((id) => <span key={id} data-square title={id}><Square passed={run.cases_passed[id]} className="h-7" size="text-[14px]" /></span>)}
        </div>
      </article>
    );
  };
  const row = (c, which, broken) => (
    <Link data-lift key={c.id} to={`/inspect/${data[which].id}/${c[`result_${which}`]}`}
      className={`p-gutter-sm ${broken ? 'bg-failure-tint border-2' : 'bg-surface-container border'} border-ink rounded hover:bg-safety-yellow-tint flex flex-col gap-gutter-xs`}>
      <span className={`font-mono text-mono-sm font-bold ${broken ? 'text-on-failure-tint' : 'text-ink'}`}>{c.id} · {TYPE_NAMES[c.type] || c.type}</span>
      <span className={`text-body-md ${broken ? 'text-ink' : 'text-ink-muted'}`}>{broken ? `${labelText(c.labels_b)}: ` : ''}{c.question}</span>
    </Link>
  );
  const column = (title, list, good) => (
    <article data-enter className="bg-surface border-2 border-ink rounded p-gutter-md flex flex-col gap-gutter-sm">
      <header className="flex items-center justify-between border-b-2 border-ink pb-gutter-sm">
        <h2 className="font-headline text-headline-md text-ink">{title}</h2>
        <span className={`inline-flex items-center gap-gutter-xs px-gutter-sm py-gutter-xs ${good ? 'bg-pass-tint text-on-pass-tint' : 'bg-failure-tint text-on-failure-tint'} border border-ink rounded font-mono text-mono-sm`}>
          <Icon name={good ? 'check' : 'close'} className="text-[14px]" />{list.length} {list.length === 1 ? 'case' : 'cases'}
        </span>
      </header>
      {!list.length && <p className="text-body-md text-ink-muted">None.</p>}
      {list.map((c) => row(c, 'b', !good))}
    </article>
  );

  return (
    <main ref={scope} className="flex-1 p-gutter-md lg:p-gutter-lg flex flex-col gap-gutter-lg min-w-0">
      <header className="flex flex-col md:flex-row md:items-end justify-between gap-gutter-md border-b-2 border-ink pb-gutter-md">
        <div className="flex flex-col gap-gutter-xs">
          <h1 className="font-display text-display-lg-mobile lg:text-display-lg text-ink">Compare versions</h1>
          <p className="text-body-md text-ink-muted max-w-prose">
            Evaluating <span className="font-mono text-mono-md text-ink">{data.b.label}</span> against baseline <span className="font-mono text-mono-md text-ink">{data.a.label}</span> on {data.shared_cases} shared cases.
            {(data.a.offline || data.b.offline) && ' Offline stand-in results do not measure a real model.'}
          </p>
        </div>
        <div className="bg-ink text-on-ink border-2 border-ink rounded px-gutter-md py-gutter-sm flex flex-wrap items-center gap-gutter-lg">
          {[['Survival delta', m.survival_rate.delta, (v) => signed(v, (x) => `${(x * 100).toFixed(1)}%`), 'text-pass-green'],
            ['p95 latency', m.latency_p95_ms.delta, (v) => signed(v, (x) => `${num(x)} ms`), 'text-safety-yellow'],
            ['Cost / run', m.total_cost_usd.delta, (v) => signed(v, money), 'text-on-ink']].map(([label, value, format, tone]) => (
              <div key={label} className="flex flex-col">
                <span className="font-label text-label-sm text-surface-dim">{label}</span>
                <Count value={value} format={format} className={`font-mono text-mono-lg tabular-nums ${tone}`} />
              </div>
          ))}
        </div>
      </header>
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-gutter-lg">
        {side('a', data.a, 'Run A')}
        {side('b', data.b, 'Run B')}
      </section>
      <section className="grid grid-cols-1 lg:grid-cols-3 gap-gutter-md items-start">
        {column('Fixed', data.fixed, true)}
        {column('Newly broken', data.broken, false)}
        <article data-enter className="bg-surface border-2 border-ink rounded p-gutter-md flex flex-col gap-gutter-sm">
          <header className="flex items-center justify-between border-b-2 border-ink pb-gutter-sm">
            <h2 className="font-headline text-headline-md text-ink">Unchanged</h2>
            <span className="font-mono text-mono-sm bg-surface-container border border-ink px-gutter-sm py-gutter-xs rounded">{data.still_passing.length + data.still_failing.length} {data.still_passing.length + data.still_failing.length === 1 ? 'case' : 'cases'}</span>
          </header>
          <div className="p-gutter-sm bg-surface-container border border-ink rounded flex flex-col gap-gutter-xs">
            <span className="font-mono text-mono-sm text-ink font-bold">{data.still_passing.length} still passing</span>
            <span className="text-body-md text-ink-muted break-words">{data.still_passing.map((c) => c.id).join(', ') || 'None.'}</span>
          </div>
          <div className="p-gutter-sm bg-surface-container border border-ink rounded flex flex-col gap-gutter-xs">
            <span className="font-mono text-mono-sm text-on-failure-tint font-bold">{data.still_failing.length} still failing</span>
            <span className="text-body-md text-ink-muted break-words">{data.still_failing.map((c) => c.id).join(', ') || 'None.'}</span>
          </div>
        </article>
      </section>
    </main>
  );
}
