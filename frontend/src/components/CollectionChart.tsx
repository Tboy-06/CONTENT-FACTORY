import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

export type HistoryPoint = { t: number; rows: number; usable: number };

const HEIGHT = 168;
const PAD = { top: 12, right: 12, bottom: 24, left: 52 };

function formatWhen(epochSeconds: number, spanSeconds: number): string {
  const d = new Date(epochSeconds * 1000);
  return spanSeconds > 36 * 3600
    ? d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' }) +
        ' ' +
        d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
    : d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
}

/** A y-range around the data with round tick steps, so small growth is still visible. */
function niceRange(lo: number, hi: number): [number, number] {
  const spread = Math.max(hi - lo, 10);
  const mag = Math.pow(10, Math.floor(Math.log10(spread / 4)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s * 4 >= spread) ?? 10 * mag;
  const min = Math.floor(lo / step) * step;
  return [min, min + step * 4];
}

/**
 * Examples collected over time (a line chart in the style of bklit's composable line
 * chart: grid, time axis, hover crosshair and readout). One line, the total, on its own
 * tight scale so slow growth and stalls are visible (bklit's "monochrome" recipe); the
 * usable count is in the readout, as on one scale it would sit flat at the bottom.
 * The line draws itself in once (the anime.js line-drawing
 * idea, done with SVG pathLength and CSS), and not at all under reduced motion.
 * A stalled harvester shows as a flat line to the right edge.
 */
export function CollectionChart({ points, total, usable }: { points: HistoryPoint[]; total: number; usable: number }) {
  const [width, setWidth] = useState(640);
  const [hover, setHover] = useState<number | null>(null);

  // A callback ref, not an effect: the chart box only exists once there are two points,
  // so an effect that ran on mount (showing the "fills in" note) never saw it.
  const roRef = useRef<ResizeObserver | null>(null);
  const boxRef = useCallback((el: HTMLDivElement | null) => {
    roRef.current?.disconnect();
    roRef.current = null;
    if (!el) return;
    const ro = new ResizeObserver(([entry]) => setWidth(Math.max(240, Math.round(entry.contentRect.width))));
    ro.observe(el);
    roRef.current = ro;
  }, []);
  useEffect(() => () => roRef.current?.disconnect(), []);

  // The latest known count reaches "now", so a stall is a flat line rather than a gap.
  const series = useMemo(() => {
    const now = Math.floor(Date.now() / 1000);
    const pts = [...points];
    const last = pts[pts.length - 1];
    if (last && now - last.t > 60) pts.push({ t: now, rows: total || last.rows, usable: usable || last.usable });
    return pts;
  }, [points, total, usable]);

  if (series.length < 2) {
    return (
      <p className="text-[13px] text-[var(--mu)]">
        The chart fills in while the studio is open: a point whenever the count changes, and one every 10
        minutes when it doesn&rsquo;t.
      </p>
    );
  }

  const t0 = series[0].t;
  const t1 = series[series.length - 1].t;
  const span = Math.max(1, t1 - t0);
  const [yMin, yMax] = niceRange(Math.min(...series.map((p) => p.rows)), Math.max(...series.map((p) => p.rows)));
  const innerW = width - PAD.left - PAD.right;
  const innerH = HEIGHT - PAD.top - PAD.bottom;
  const x = (t: number) => PAD.left + ((t - t0) / span) * innerW;
  const y = (v: number) => PAD.top + innerH - ((v - yMin) / (yMax - yMin)) * innerH;
  const line = series.map((p, i) => `${i ? 'L' : 'M'}${x(p.t).toFixed(1)},${y(p.rows).toFixed(1)}`).join(' ');
  const ticks = [0, 1, 2, 3, 4].map((i) => yMin + ((yMax - yMin) * i) / 4);

  const onMove = (e: React.PointerEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const tx = t0 + ((e.clientX - rect.left - PAD.left) / innerW) * span;
    let best = 0;
    for (let i = 1; i < series.length; i++) if (Math.abs(series[i].t - tx) < Math.abs(series[best].t - tx)) best = i;
    setHover(best);
  };
  const h = hover !== null ? series[hover] : null;
  const first = series[0];
  const lastPt = series[series.length - 1];
  const summary = `Examples collected from ${formatWhen(t0, span)} to ${formatWhen(t1, span)}: ${first.rows.toLocaleString()} to ${lastPt.rows.toLocaleString()} in all, ${first.usable.toLocaleString()} to ${lastPt.usable.toLocaleString()} usable.`;

  return (
    <div ref={boxRef} className="relative w-full min-w-0 overflow-hidden">
      <svg
        width={width}
        height={HEIGHT}
        role="img"
        aria-label={summary}
        onPointerMove={onMove}
        onPointerLeave={() => setHover(null)}
        className="block touch-none"
      >
        {ticks.map((v) => (
          <g key={v}>
            <line x1={PAD.left} x2={width - PAD.right} y1={y(v)} y2={y(v)} stroke="var(--ln)" />
            <text x={PAD.left - 8} y={y(v) + 4} textAnchor="end" className="timecode" fontSize="11" fill="var(--faint)">
              {Math.round(v).toLocaleString()}
            </text>
          </g>
        ))}
        {[t0, t0 + span / 2, t1].map((t, i) => (
          <text
            key={i}
            x={x(t)}
            y={HEIGHT - 6}
            textAnchor={i === 0 ? 'start' : i === 2 ? 'end' : 'middle'}
            className="timecode"
            fontSize="11"
            fill="var(--faint)"
          >
            {formatWhen(t, span)}
          </text>
        ))}
        <path d={line} fill="none" stroke="var(--ac-text)" strokeWidth={2} strokeLinejoin="round" pathLength={1} className="chart-draw" />
        {h && (
          <g aria-hidden="true">
            <line x1={x(h.t)} x2={x(h.t)} y1={PAD.top} y2={PAD.top + innerH} stroke="var(--input-border)" />
            <circle cx={x(h.t)} cy={y(h.rows)} r={3.5} fill="var(--ac-text)" stroke="var(--gl)" strokeWidth={2} />
          </g>
        )}
      </svg>
      {h && (
        <div
          aria-hidden="true"
          className="pointer-events-none absolute top-1 rounded-md border border-[var(--ln)] bg-[var(--gl2)] px-2.5 py-1.5 text-[12px] text-[var(--tx)] shadow-sm"
          style={{ left: Math.min(Math.max(x(h.t) - 80, PAD.left), width - 172), width: 160 }}
        >
          <div className="timecode text-[var(--mu)]">{formatWhen(h.t, span)}</div>
          <div>
            <span className="timecode">{h.rows.toLocaleString()}</span> examples
          </div>
          <div className="text-[var(--mu)]">
            <span className="timecode">{h.usable.toLocaleString()}</span> usable
          </div>
        </div>
      )}
    </div>
  );
}
