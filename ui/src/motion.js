import { useRef } from 'react';
import gsap from 'gsap';
import { useGSAP } from '@gsap/react';
import { ScrollTrigger } from 'gsap/ScrollTrigger';

gsap.registerPlugin(useGSAP, ScrollTrigger);
const EASE = 'power3.out';
export const reduced = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/** Entrance choreography for one screen. Re-runs when `key` changes, never on polling updates.
 *  [data-enter] panels slide in (on scroll if below the fold), [data-square] tiles lock in,
 *  [data-bar] bars grow from the left. */
export function usePageMotion(key) {
  const scope = useRef(null);
  useGSAP(() => {
    if (reduced() || !scope.current) return;
    const q = gsap.utils.selector(scope);
    const above = [];
    const below = [];
    q('[data-enter]').forEach((el) => (el.getBoundingClientRect().top < window.innerHeight ? above : below).push(el));
    const from = { autoAlpha: 0, y: 18 };
    const to = { autoAlpha: 1, y: 0, duration: 0.45, ease: EASE, clearProps: 'transform,opacity,visibility' };
    if (above.length) gsap.fromTo(above, from, { ...to, stagger: 0.06 });
    if (below.length) {
      gsap.set(below, from);
      ScrollTrigger.batch(below, { start: 'top 92%', once: true, onEnter: (els) => gsap.to(els, { ...to, stagger: 0.06 }) });
    }
    const squares = q('[data-square]');
    if (squares.length) {
      gsap.fromTo(squares, { autoAlpha: 0, scale: 0.4 }, {
        autoAlpha: 1, scale: 1, duration: 0.3, ease: 'back.out(2)', delay: 0.15,
        stagger: { amount: Math.min(0.8, squares.length * 0.015) }, clearProps: 'transform,opacity,visibility',
      });
    }
    const bars = q('[data-bar]');
    if (bars.length) {
      gsap.fromTo(bars, { scaleX: 0 }, {
        scaleX: 1, transformOrigin: '0 50%', duration: 0.8, ease: EASE, delay: 0.25, stagger: 0.04, clearProps: 'transform',
      });
    }
  }, { scope, dependencies: [key], revertOnUpdate: true });
  return scope;
}

/** A figure that counts to its new value. */
export function useCountUp(value, format) {
  const ref = useRef(null);
  const last = useRef(0);
  useGSAP(() => {
    if (!ref.current) return;
    if (value == null || reduced()) { ref.current.textContent = format(value); last.current = value ?? 0; return; }
    const box = { v: last.current };
    gsap.to(box, {
      v: value, duration: 0.7, ease: EASE,
      onUpdate: () => { last.current = box.v; if (ref.current) ref.current.textContent = format(box.v); },
    });
  }, { dependencies: [value] });
  return ref;
}

/** Pop for a tile or log line that has just appeared. */
export function popIn(el, vars = { scale: 0.3 }) {
  if (el && !el.dataset.popped && !reduced()) {
    el.dataset.popped = '1';
    gsap.from(el, { ...vars, autoAlpha: 0, duration: 0.28, ease: 'back.out(2)', clearProps: 'transform,opacity,visibility' });
  }
}
