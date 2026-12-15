import { useEffect, useRef, useState } from 'react';

/**
 * A number that rolls from its previous value to a new one (the React Bits "Count Up"
 * idea), so a live count like the Training total visibly grows instead of jumping.
 * Only a change rolls; the first value shows at once. Reduced motion shows the value
 * straight away.
 */
export function useCountUp(value: number, durationMs = 700): number {
  const [shown, setShown] = useState(value);
  const fromRef = useRef(value);
  const frameRef = useRef<number | null>(null);

  useEffect(() => {
    const from = fromRef.current;
    fromRef.current = value;
    if (from === value) return;
    const reduce =
      typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    if (reduce || !Number.isFinite(from)) {
      setShown(value);
      return;
    }
    const start = performance.now();
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / durationMs);
      const eased = 1 - Math.pow(1 - t, 3); // ease-out: fast start, gentle landing
      setShown(Math.round(from + (value - from) * eased));
      if (t < 1) frameRef.current = requestAnimationFrame(step);
    };
    frameRef.current = requestAnimationFrame(step);
    return () => {
      if (frameRef.current !== null) cancelAnimationFrame(frameRef.current);
    };
  }, [value, durationMs]);

  return shown;
}

export function CountUp({ value, className }: { value: number; className?: string }) {
  const shown = useCountUp(value);
  // Screen readers get the final value once, not every rolling frame.
  return (
    <span className={className}>
      <span aria-hidden="true">{shown.toLocaleString()}</span>
      <span className="sr-only">{value.toLocaleString()}</span>
    </span>
  );
}
