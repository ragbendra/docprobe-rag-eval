import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { Link, NavLink, useLocation } from 'react-router-dom';
import gsap from 'gsap';
import { useGSAP } from '@gsap/react';
import { useCountUp, reduced } from './motion.js';

export const Icon = ({ name, className = '' }) => (
  <span className={`material-symbols-outlined ${className}`} aria-hidden="true">{name}</span>
);

export const Logo = ({ className = 'w-8 h-8 shrink-0' }) => (
  <svg className={className} viewBox="0 0 32 32" aria-hidden="true">
    <circle cx="16" cy="16" r="15" fill="#FFC800" stroke="#14213D" strokeWidth="2" />
    <path d="M16 1 A15 15 0 0 1 31 16 L16 16 Z" fill="#14213D" />
    <path d="M16 31 A15 15 0 0 1 1 16 L16 16 Z" fill="#14213D" />
    <circle cx="16" cy="16" r="15" fill="none" stroke="#14213D" strokeWidth="2" />
  </svg>
);

const NAV = [
  ['/', 'grid_view', 'Overview'], ['/lab', 'biotech', 'Attack lab'], ['/runs', 'play_circle', 'Runs'],
  ['/compare', 'compare_arrows', 'Compare'], ['/chat', 'forum', 'Chat'],
];
const ITEM = 'flex items-center gap-gutter-sm px-gutter-sm py-gutter-sm border-2 rounded font-label text-label-lg';

export function Sidebar({ subject }) {
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  useEffect(() => setOpen(false), [pathname]);
  return (
    <aside className="w-full lg:w-[216px] lg:min-h-screen bg-surface border-b-2 lg:border-b-0 lg:border-r-2 border-ink flex flex-col justify-between shrink-0">
      <div>
        <div className="flex items-center justify-between p-gutter-md border-b-2 border-ink">
          <Link to="/" className="flex items-center gap-gutter-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink">
            <Logo />
            <div className="flex flex-col">
              <span className="font-headline text-title-md text-ink leading-none">DocProbe</span>
              <span className="font-mono text-mono-sm text-ink-muted">Bay 04</span>
            </div>
          </Link>
          <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} aria-label="Toggle navigation"
            className="lg:hidden inline-flex items-center justify-center w-9 h-9 bg-surface border-2 border-ink rounded">
            <Icon name="menu" className="text-[20px]" />
          </button>
        </div>
        <nav aria-label="Primary" className={`${open ? 'flex' : 'hidden'} lg:flex flex-col gap-gutter-xs p-gutter-sm`}>
          {NAV.map(([to, icon, name]) => {
            const active = to === '/' ? pathname === '/' || pathname.startsWith('/inspect') : pathname.startsWith(to);
            return (
              <NavLink key={to} to={to}
                className={`${ITEM} ${active ? 'bg-safety-yellow text-on-safety-yellow border-ink' : 'text-ink hover:bg-surface-container border-transparent'}`}>
                <Icon name={icon} className="text-[18px]" />
                <span>{name}</span>
              </NavLink>
            );
          })}
        </nav>
      </div>
      <div className="hidden lg:flex flex-col gap-gutter-xs p-gutter-md border-t-2 border-ink bg-surface-container">
        <span className="font-label text-label-sm text-ink-muted">Target subject</span>
        <span className="font-mono text-mono-sm text-ink break-all">{subject.name}</span>
        <span className="font-mono text-mono-sm text-ink-muted">{subject.detail}</span>
      </div>
    </aside>
  );
}

export function Panel({ state, title, children, action }) {
  const error = state === 'error';
  return (
    <section data-enter className={`${error ? 'bg-failure-tint' : 'bg-surface'} border-2 border-ink rounded p-gutter-xl flex flex-col items-center justify-center gap-gutter-md min-h-[420px] text-center`}>
      {state === 'loading' && <Logo className="w-16 h-16 animate-spin" />}
      {state === 'empty' && <Icon name="grid_off" className="text-[40px] text-ink-muted" />}
      {error && <Icon name="error" className="text-[40px] text-on-failure-tint" />}
      <h2 className={`font-headline text-headline-md ${error ? 'text-on-failure-tint' : 'text-ink'}`}>{title}</h2>
      <p className={`text-body-md max-w-md ${error ? 'text-ink' : 'text-ink-muted'}`}>{children}</p>
      {action}
    </section>
  );
}

export function Notice({ children, onClose }) {
  if (!children) return null;
  return (
    <div role="alert" className="flex items-center justify-between gap-gutter-sm bg-failure-tint text-on-failure-tint border-2 border-ink rounded px-gutter-md py-gutter-sm font-label text-label-lg">
      <span>{children}</span>
      {onClose && <button type="button" onClick={onClose} aria-label="Dismiss"><Icon name="close" className="text-[18px]" /></button>}
    </div>
  );
}

export function Count({ value, format, className }) {
  const ref = useCountUp(value, format);
  return <span ref={ref} className={className} />;
}

export function Square({ passed, className, size = 'text-[16px]' }) {
  const tone = passed ? 'bg-pass-green text-on-pass-green' : 'bg-failure-red hatch-fail text-on-failure-red';
  return (
    <span className={`${className} ${tone} border-2 border-ink rounded flex items-center justify-center`}>
      <Icon name={passed ? 'check' : 'close'} className={size} />
    </span>
  );
}

/** Run picker that looks exactly like the element it wraps: an invisible select lies on top. */
export function RunSwitch({ runs, value, onChange, label = 'Switch run', children }) {
  if (!runs || runs.length < 2) return children;
  return (
    <span className="relative inline-flex items-center gap-gutter-xs rounded hover:opacity-70 focus-within:ring-2 focus-within:ring-ink">
      {children}
      <Icon name="expand_more" className="text-[18px] text-ink" />
      <select aria-label={label} title={label} value={value || ''} onChange={(e) => onChange(e.target.value)}
        className="absolute inset-0 w-full h-full opacity-0 cursor-pointer">
        {runs.map((r) => <option key={r.id} value={r.id}>{r.id} · {r.label}</option>)}
      </select>
    </span>
  );
}

export function Dialog({ title, onClose, children }) {
  const ref = useRef(null);
  useGSAP(() => {
    if (reduced()) return;
    gsap.from(ref.current, { autoAlpha: 0, duration: 0.15 });
    gsap.from(ref.current.firstElementChild, { y: 24, scale: 0.97, duration: 0.3, ease: 'back.out(1.6)' });
  }, { scope: ref });
  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);
  return createPortal(
    <div ref={ref} className="fixed inset-0 z-50 bg-ink/50 flex items-center justify-center p-gutter-md" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div role="dialog" aria-modal="true" aria-label={title} className="w-full max-w-xl max-h-[85vh] overflow-y-auto bg-surface border-2 border-ink rounded p-gutter-lg flex flex-col gap-gutter-md">
        <h2 className="font-headline text-headline-md text-ink border-b-2 border-ink pb-gutter-sm">{title}</h2>
        {children}
      </div>
    </div>,
    document.body,
  );
}

export const BUTTON = 'inline-flex items-center justify-center gap-gutter-sm px-gutter-md py-gutter-sm border-2 border-ink rounded font-label text-label-lg';
export const PRIMARY = `${BUTTON} bg-safety-yellow text-on-safety-yellow hover:bg-safety-yellow-tint`;
export const SECONDARY = `${BUTTON} bg-surface text-ink hover:bg-surface-container`;
export const FIELD = 'w-full px-gutter-sm py-gutter-sm bg-surface text-ink font-mono text-mono-md border-2 border-ink rounded focus:ring-2 focus:ring-safety-yellow focus:border-ink';
