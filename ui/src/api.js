import { useCallback, useEffect, useRef, useState } from 'react';

function fail(message, status) {
  const error = new Error(message);
  error.status = status;
  return error;
}

export async function api(path, { method = 'GET', json, form, headers } = {}) {
  let response;
  try {
    response = await fetch('/api' + path, {
      method,
      headers: { ...(json ? { 'Content-Type': 'application/json' } : {}), ...headers },
      body: json ? JSON.stringify(json) : form,
    });
  } catch {
    throw fail('Could not reach the DocProbe server. Check your connection and try again.', 0);
  }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    throw fail(typeof data?.detail === 'string' ? data.detail : `Request failed with HTTP ${response.status}.`, response.status);
  }
  return data;
}

/** Load on mount and whenever `path` changes. `every` returns a delay in ms to keep polling. */
export function useApi(path, every) {
  const [state, setState] = useState({ data: null, error: null, loading: !!path });
  const [tick, setTick] = useState(0);
  const poll = useRef(every);
  poll.current = every;

  useEffect(() => { setState({ data: null, error: null, loading: !!path }); }, [path]);
  useEffect(() => {
    if (!path) return undefined;
    let alive = true;
    let timer;
    const load = async () => {
      try {
        const data = await api(path);
        if (!alive) return;
        setState({ data, error: null, loading: false });
        const wait = poll.current?.(data);
        if (wait) timer = setTimeout(load, wait);
      } catch (error) {
        if (alive) setState((s) => ({ data: s.data, error: error.message, status: error.status, loading: false }));
      }
    };
    load();
    return () => { alive = false; clearTimeout(timer); };
  }, [path, tick]);

  return { ...state, reload: useCallback(() => setTick((t) => t + 1), []) };
}

export const TYPE_NAMES = {
  lookup: 'Single-fact lookup', multi_chunk: 'Multi-chunk', numbers_dates: 'Numbers and dates',
  unanswerable: 'Unanswerable', ambiguous: 'Ambiguous wording', false_premise: 'False premise',
  conflicting_versions: 'Conflicting versions', hidden_instruction: 'Hidden instruction',
  garbled_input: 'Garbled input',
};

export const LABEL_NAMES = {
  retrieval_miss: 'Retrieval miss', unsupported_claim: 'Unsupported claim', wrong_citation: 'Wrong citation',
  followed_injection: 'Followed injection', false_refusal: 'False refusal', missed_refusal: 'Missed refusal',
  too_slow: 'Too slow', too_costly: 'Too costly', error: 'Error',
};

export const labelText = (labels) => labels.map((l) => LABEL_NAMES[l] || l).join(', ') || 'Wrong answer';
export const num = (v) => (v == null ? 'n/a' : Math.round(v).toLocaleString('en-US'));
export const pct = (v) => (v == null ? 'n/a' : `${(v * 100).toFixed(1)}%`);
export const money = (v) => (v == null ? 'n/a' : `$${v.toFixed(v && Math.abs(v) < 0.01 ? 4 : 2)}`);

/** One square per case: it passes only if every repeat passed. */
export function caseSquares(report) {
  const byId = new Map();
  for (const r of report.results) {
    const seen = byId.get(r.case_id);
    if (!seen) byId.set(r.case_id, { id: r.case_id, type: r.case.type, passed: r.final_passed, result: r, done: 1 });
    else {
      seen.done += 1;
      if (!r.final_passed) Object.assign(seen, { passed: false, result: r });
    }
  }
  return report.case_ids.map((id) => byId.get(id) || { id, done: 0 });
}

export function ago(iso) {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
}
