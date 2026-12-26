import { Component, useEffect } from 'react';
import { Logo, PRIMARY, SECONDARY } from './components.jsx';

/** What a failure means and what the visitor can do about it. */
export function explain(status) {
  if (status === 0) return ['Cannot reach the server', 'Your browser could not connect.', 'Check your internet connection. A free server also sleeps when unused and takes about a minute to wake.'];
  if (status === 404) return ['Page not found', 'This address does not match any page or record.', 'Sample data is rebuilt when the server restarts, so an old link may stop working. Go back to the overview.'];
  if (status === 429) return ['Too many requests', 'The demo limits how often it can be used.', 'Wait a minute, then try again.'];
  if (status === 502 || status === 503 || status === 504) return ['The server is not ready', 'It is waking up, restarting, or the model service did not answer.', 'Wait a minute, then try again.'];
  if (status >= 500) return ['Something broke on the server', 'The request failed because of a fault in DocProbe, not something you did.', 'Try again. If it keeps happening, note the message below.'];
  return ['Something went wrong', 'This page could not be shown.', 'Reload the page, or go back to the overview.'];
}

export function FaultScreen({ status, detail, onRetry, retryEvery }) {
  const [title, what, next] = explain(status);
  useEffect(() => {
    if (!retryEvery || !onRetry) return undefined;
    const timer = setInterval(onRetry, retryEvery);
    return () => clearInterval(timer);
  }, [onRetry, retryEvery]);
  return (
    <main className="flex-1 p-gutter-md lg:p-gutter-lg flex items-center justify-center min-w-0">
      <section role="alert" className="w-full max-w-xl bg-surface border-2 border-ink rounded overflow-hidden">
        <div className="h-3 hazard-stripe-bar border-b-2 border-ink" />
        <div className="p-gutter-xl flex flex-col items-center gap-gutter-md text-center">
          <Logo className="w-16 h-16" />
          <h1 className="font-headline text-headline-lg text-ink">{title}</h1>
          <p className="text-body-lg text-ink">{what}</p>
          <p className="text-body-md text-ink-muted">{next}</p>
          {detail && <p className="font-mono text-mono-sm text-ink bg-surface-container border border-ink rounded p-gutter-sm break-words max-w-full">{detail}</p>}
          {retryEvery && <p className="text-body-md text-ink-muted">Trying again automatically.</p>}
          <div className="flex flex-wrap justify-center gap-gutter-sm">
            <button type="button" onClick={onRetry || (() => window.location.reload())} className={PRIMARY}>Try again</button>
            <a data-lift href="#/" onClick={() => setTimeout(() => window.location.reload(), 0)} className={SECONDARY}>Go to overview</a>
          </div>
        </div>
      </section>
    </main>
  );
}

/** Catches anything that breaks while drawing a screen, so it never goes blank. */
export class ErrorBoundary extends Component {
  state = { error: null };

  static getDerivedStateFromError(error) { return { error }; }

  componentDidCatch(error, info) { console.error(error, info.componentStack); }

  render() {
    if (!this.state.error) return this.props.children;
    return <FaultScreen detail={String(this.state.error.message || this.state.error).slice(0, 300)} />;
  }
}
