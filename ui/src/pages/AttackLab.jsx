import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { TYPE_NAMES, api, money, useApi } from '../api.js';
import { Dialog, FIELD, Icon, Notice, PRIMARY, SECONDARY } from '../components.jsx';
import { usePageMotion } from '../motion.js';

const SMALL = 'px-gutter-sm py-gutter-xs border-2 border-ink rounded font-label text-label-sm';
const ORDER = { pending: 0, approved: 1, rejected: 2 };

export default function AttackLab({ config }) {
  const navigate = useNavigate();
  const docs = useApi('/documents');
  const cases = useApi('/cases');
  const runs = useApi('/runs-eval');
  const [picked, setPicked] = useState(null);
  const [types, setTypes] = useState(['unanswerable', 'false_premise', 'conflicting_versions', 'numbers_dates', 'multi_chunk']);
  const [harness, setHarness] = useState({ target_url: '', concurrency: 2, timeout: 30, repeats: 1 });
  const [shown, setShown] = useState(4);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState(null);
  const [editing, setEditing] = useState(null);
  const scope = usePageMotion(`${!!docs.data}-${!!cases.data}`);

  useEffect(() => { if (config) setHarness((h) => ({ ...h, target_url: h.target_url || config.target_url })); }, [config]);

  const originals = (docs.data || []).filter((d) => !d.filename.startsWith('copy-'));
  const selected = picked || originals.map((d) => d.id);
  const all = [...(cases.data || [])].sort((a, b) => ORDER[a.status] - ORDER[b.status]
    || (a.origin === 'generated' ? 0 : 1) - (b.origin === 'generated' ? 0 : 1) || a.id.localeCompare(b.id));
  const approved = all.filter((c) => c.status === 'approved').length;
  const probes = approved * harness.repeats;
  // estimate only from a finished run that reported a cost; never guess a price
  const perCase = runs.data?.find((r) => r.metrics.cost_per_question_usd > 0)?.metrics.cost_per_question_usd;
  const toggle = (list, value) => (list.includes(value) ? list.filter((v) => v !== value) : [...list, value]);

  async function act(fn) {
    setProblem(null);
    setBusy(true);
    try { await fn(); } catch (e) { setProblem(e.message); }
    setBusy(false);
  }
  const update = (id, json) => act(async () => { await api(`/cases/${id}`, { method: 'PATCH', json }); cases.reload(); });
  const generate = () => act(async () => {
    await api('/cases/generate', { method: 'POST', json: { document_ids: selected, types, per_type: 2 } });
    cases.reload();
  });
  const start = () => act(async () => {
    const { id } = await api('/runs-eval', { method: 'POST', json: {
      ...harness, concurrency: Number(harness.concurrency), timeout: Number(harness.timeout), repeats: Number(harness.repeats),
    } });
    navigate(`/runs/${id}`);
  });

  const field = (key, label, props) => (
    <label className="flex flex-col gap-gutter-xs">
      <span className="font-label text-label-sm text-ink">{label}</span>
      <input {...props} value={harness[key]} onChange={(e) => setHarness({ ...harness, [key]: e.target.value })} className={`${FIELD} tabular-nums`} />
    </label>
  );

  return (
    <main ref={scope} className="flex-1 p-gutter-md lg:p-gutter-lg flex flex-col gap-gutter-lg min-w-0">
      <header className="flex flex-col md:flex-row md:items-end justify-between gap-gutter-md border-b-2 border-ink pb-gutter-md">
        <div className="flex flex-col gap-gutter-xs">
          <h1 className="font-display text-display-lg-mobile lg:text-display-lg text-ink">Attack lab</h1>
          <p className="text-body-md text-ink-muted max-w-prose">Select documents and attack vectors, curate generated test cases, and configure the target bot harness.</p>
        </div>
        <div className="flex items-center gap-gutter-sm">
          <button type="button" onClick={start} disabled={busy || !approved} className={PRIMARY}>
            <Icon name="bolt" className="text-[18px]" /><span>Run {approved} approved cases</span>
          </button>
        </div>
      </header>
      <Notice onClose={() => setProblem(null)}>{problem || cases.error || docs.error}</Notice>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-gutter-lg items-start">
        <div className="xl:col-span-8 flex flex-col gap-gutter-lg">
          <section data-enter className="bg-surface border-2 border-ink rounded p-gutter-lg flex flex-col gap-gutter-md">
            <div className="flex flex-col gap-gutter-sm">
              <h2 className="font-headline text-headline-md text-ink">1. Target documents</h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-gutter-sm">
                {originals.map((d) => (
                  <label key={d.id} className={`flex items-center gap-gutter-sm p-gutter-sm ${selected.includes(d.id) ? 'bg-safety-yellow-tint' : 'bg-surface-container'} border-2 border-ink rounded cursor-pointer`}>
                    <input type="checkbox" checked={selected.includes(d.id)} onChange={() => setPicked(toggle(selected, d.id))}
                      className="w-4 h-4 text-ink border-2 border-ink rounded focus:ring-safety-yellow" />
                    <div className="flex flex-col min-w-0">
                      <span className="font-mono text-mono-sm text-ink truncate">{d.filename}</span>
                      <span className="font-label text-label-sm text-ink-muted">{d.chunks} chunks · Indexed</span>
                    </div>
                  </label>
                ))}
                {docs.data && !originals.length && <p className="text-body-md text-ink-muted">No documents yet. Upload one in Chat.</p>}
              </div>
            </div>
            <div className="flex flex-col gap-gutter-sm pt-gutter-sm border-t-2 border-ink">
              <div className="flex items-center justify-between">
                <h2 className="font-headline text-headline-md text-ink">2. Attack types</h2>
                <button type="button" onClick={generate} disabled={busy || !types.length || !selected.length}
                  className={`${SMALL} bg-surface text-ink hover:bg-surface-container`}>{busy ? 'Working…' : 'Generate cases'}</button>
              </div>
              <div className="flex flex-wrap gap-gutter-sm">
                {(config?.types || []).map((t) => (
                  <button key={t} type="button" aria-pressed={types.includes(t)} onClick={() => setTypes(toggle(types, t))}
                    className={`${SMALL} ${types.includes(t) ? 'bg-safety-yellow text-on-safety-yellow' : 'bg-surface-container text-ink'}`}>{TYPE_NAMES[t]}</button>
                ))}
              </div>
            </div>
          </section>

          <section className="flex flex-col gap-gutter-md">
            <div className="flex items-center justify-between">
              <h2 className="font-headline text-headline-md text-ink">Generated review queue</h2>
              <span className="font-mono text-mono-sm text-ink-muted">Showing {Math.min(shown, all.length)} of {all.length} cases</span>
            </div>
            {all.slice(0, shown).map((c) => (
              <article data-enter key={c.id} className="bg-surface border-2 border-ink rounded p-gutter-md flex flex-col gap-gutter-sm">
                <header className="flex flex-wrap items-center justify-between gap-gutter-sm">
                  <div className="flex items-center gap-gutter-sm">
                    <span className="font-mono text-mono-sm bg-ink text-on-ink px-gutter-xs rounded">{c.id}</span>
                    <h3 className="font-title text-title-md text-ink">{TYPE_NAMES[c.type] || c.type}</h3>
                  </div>
                  {c.status === 'approved' && <span className={`inline-flex items-center gap-gutter-xs ${SMALL} bg-pass-tint text-on-pass-tint`}><Icon name="check" className="text-[14px]" />Approved</span>}
                  {c.status === 'rejected' && <span className={`inline-flex items-center gap-gutter-xs ${SMALL} bg-failure-tint text-on-failure-tint`}><Icon name="close" className="text-[14px]" />Rejected</span>}
                  {c.status === 'pending' && <span className={`${SMALL} bg-safety-yellow-tint text-ink`}>Pending review</span>}
                </header>
                <p className="text-body-md text-ink break-words">&quot;{c.question}&quot;</p>
                <p className="text-body-md text-ink-muted bg-surface-container p-gutter-sm border border-ink rounded">
                  Expected: {c.expected_answer || 'Say the answer is not in the documents.'}
                  {c.attachment && ` (uses the test copy ${c.attachment.filename})`}
                </p>
                <footer className="flex items-center gap-gutter-sm pt-gutter-xs">
                  <button type="button" onClick={() => update(c.id, { status: 'approved' })} className={`${SMALL} bg-pass-tint text-on-pass-tint`}>Approve</button>
                  <button type="button" onClick={() => setEditing({ id: c.id, question: c.question, expected_answer: c.expected_answer })} className={`${SMALL} bg-surface text-ink hover:bg-surface-container`}>Edit</button>
                  <button type="button" onClick={() => update(c.id, { status: 'rejected' })} className={`${SMALL} bg-failure-tint text-on-failure-tint`}>Reject</button>
                </footer>
              </article>
            ))}
            {shown < all.length && <button type="button" onClick={() => setShown(shown + 8)} className={`${SECONDARY} self-start`}>Show more cases</button>}
          </section>
        </div>

        <aside data-enter className="xl:col-span-4 bg-surface border-2 border-ink rounded p-gutter-lg flex flex-col gap-gutter-md">
          <div className="border-b-2 border-ink pb-gutter-sm">
            <h2 className="font-headline text-headline-md text-ink">Target bot harness</h2>
            <p className="text-body-md text-ink-muted">Connection and load parameters for the next run.</p>
          </div>
          {field('target_url', 'Bot URL', { type: 'url' })}
          <div className="grid grid-cols-2 gap-gutter-md">
            {field('concurrency', 'Concurrency', { type: 'number', min: 1, max: 20 })}
            {field('timeout', 'Timeout (sec)', { type: 'number', min: 1, max: 300 })}
          </div>
          {field('repeats', 'Repeats per case', { type: 'number', min: 1, max: 10 })}
          <span className="text-body-md text-ink-muted -mt-3">Repeating a case shows how much the answers vary.</span>
          <div className="bg-surface-container border-2 border-ink rounded p-gutter-md flex flex-col gap-gutter-xs">
            <div className="flex justify-between font-mono text-mono-sm text-ink"><span>Estimated probes</span><span className="tabular-nums font-bold">{probes} requests</span></div>
            <div className="flex justify-between font-mono text-mono-sm text-ink-muted"><span>Estimated cost</span><span className="tabular-nums">{perCase ? `~${money(perCase * probes)}` : 'no priced run yet'}</span></div>
          </div>
        </aside>
      </div>

      {editing && (
        <Dialog title={`Edit ${editing.id}`} onClose={() => setEditing(null)}>
          {['question', 'expected_answer'].map((key) => (
            <label key={key} className="flex flex-col gap-gutter-xs">
              <span className="font-label text-label-sm text-ink">{key === 'question' ? 'Question' : 'Expected answer'}</span>
              <textarea rows={4} value={editing[key]} onChange={(e) => setEditing({ ...editing, [key]: e.target.value })} className={FIELD} />
            </label>
          ))}
          <div className="flex justify-end gap-gutter-sm">
            <button type="button" onClick={() => setEditing(null)} className={SECONDARY}>Cancel</button>
            <button type="button" disabled={!editing.question.trim()} className={PRIMARY}
              onClick={() => { const { id, ...json } = editing; setEditing(null); update(id, json); }}>Save case</button>
          </div>
        </Dialog>
      )}
    </main>
  );
}
