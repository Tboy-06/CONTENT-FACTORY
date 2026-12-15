import { useRef, useState } from 'react';
import { useHouseQuotas, useContinueHarvesterMilestone } from '../api/client';
import { Button, ConfirmDialog, Meta, Progress } from '../components/ui';
import { CountUp } from '../components/CountUp';
import { CollectionChart } from '../components/CollectionChart';

const HOUSE_DEFS = [
  { key: 'HOUSE_1_HOOK_PSYCHOLOGY', id: 'HOUSE_1', short: 'H1', name: 'Hook psychology' },
  { key: 'HOUSE_2_SCREENWRITER_ARC', id: 'HOUSE_2', short: 'H2', name: 'Screenwriter arc' },
  { key: 'HOUSE_3_VISUAL_DIRECTOR', id: 'HOUSE_3', short: 'H3', name: 'Visual director' },
  { key: 'HOUSE_4_SOUND_AND_CUT_EDITOR', id: 'HOUSE_4', short: 'H4', name: 'Sound & cut' },
  { key: 'HOUSE_5_COPILOT_AND_REFLEXION', id: 'HOUSE_5', short: 'H5', name: 'Learned rules' }
];

function formatAge(minutes: number): string {
  if (minutes < 60) return `${Math.max(1, Math.round(minutes))} min`;
  const h = Math.floor(minutes / 60);
  const m = Math.round(minutes % 60);
  return m ? `${h} h ${m} min` : `${h} h`;
}

// The harvester saves a new example every few minutes while it works. Longer than this
// with nothing new means it is running but stuck (search, subtitles or the model failing).
const STALLED_AFTER_MINUTES = 30;

function formatCompactCount(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(n % 1_000_000 === 0 ? 0 : 1)}M`;
  if (n >= 1_000) return `${Math.round(n / 1_000)}k`;
  return String(n);
}

/**
 * Progress of the local training dataset the harvester collects for the director model.
 * Moved off the Overview, which is about videos.
 */
export default function Training() {
  const { data: houseQuotas } = useHouseQuotas();
  const continueMilestoneMutation = useContinueHarvesterMilestone();
  const initialRecordCountRef = useRef<number | null>(null);
  const [hoveredHouseIdx, setHoveredHouseIdx] = useState<number>(0);
  const [confirmRaiseCap, setConfirmRaiseCap] = useState(false);

  const qData = houseQuotas?.data;
  const totalRecords = qData?.total_records ?? 0;
  const targetRecords = qData?.target_total ?? 0;
  const milestoneCap = qData?.current_milestone_cap ?? 0;
  const milestoneStep = qData?.milestone_step ?? 1;
  const milestoneStatus = qData?.milestone_status ?? 'IDLE';
  const isHarvesterLive = Boolean(qData?.harvester_active);
  const isPausedForRender =
    Boolean(qData?.render_lock_active) || milestoneStatus === 'PAUSED_FOR_ACTIVE_RENDER';
  const lastHarvestedItem = qData?.last_harvested_item ?? null;
  const lastNewMs = lastHarvestedItem?.timestamp ? Date.parse(lastHarvestedItem.timestamp) : NaN;
  const minutesSinceNew = Number.isFinite(lastNewMs) ? (Date.now() - lastNewMs) / 60000 : null;
  const isStalled =
    isHarvesterLive && !isPausedForRender && minutesSinceNew !== null && minutesSinceNew > STALLED_AFTER_MINUTES;
  const housesMap = qData?.houses || {};
  const usable = qData?.usable;
  const leftOutTotal = usable ? Object.values(usable.left_out).reduce((a, b) => a + b, 0) : 0;

  if (initialRecordCountRef.current === null && totalRecords > 0) {
    initialRecordCountRef.current = totalRecords;
  }
  const sessionDelta =
    initialRecordCountRef.current !== null ? Math.max(0, totalRecords - initialRecordCountRef.current) : 0;

  const phaseNumber =
    milestoneCap > 0 ? Math.max(1, Math.round(milestoneCap / Math.max(1, milestoneStep))) : null;
  const houseMilestoneTarget = Math.max(1, Math.round(milestoneCap / 5));

  const houseChartData = HOUSE_DEFS.map((hd) => {
    const count = housesMap?.[hd.key]?.count ?? 0;
    const openSubRooms = Object.values(housesMap?.[hd.key]?.sub_rooms || {}).filter(
      (sr: any) => sr?.status === 'OPEN'
    ).length;
    const pct = milestoneCap > 0 ? Math.min(100, Number(((count / houseMilestoneTarget) * 100).toFixed(1))) : 0;
    const usableCount = usable?.usable_by_house?.[hd.key];
    return { ...hd, count, openSubRooms, pct, usableCount };
  });
  const maxHouseCount = Math.max(...houseChartData.map((h) => h.count), 100);

  const statusLabel =
    milestoneStatus === 'PAUSED_AT_100K_CHECKPOINT'
      ? 'Checkpoint reached'
      : isPausedForRender
      ? 'Paused while a video renders'
      : isStalled
      ? `Running, but nothing new for ${formatAge(minutesSinceNew as number)}`
      : isHarvesterLive
      ? 'Collecting'
      : 'Idle';
  const statusTally: 'live' | 'warn' | 'ok' =
    isHarvesterLive && !isPausedForRender && !isStalled
      ? 'live'
      : isStalled || isPausedForRender || milestoneStatus === 'PAUSED_AT_100K_CHECKPOINT'
      ? 'warn'
      : 'ok';

  const canRaiseCap = milestoneCap > 0 && milestoneCap < targetRecords;
  const hovered = houseChartData[hoveredHouseIdx];

  return (
    <div className="flex flex-col gap-5 pb-6">
      <div>
        <h1 className="page-title">Training</h1>
        <p className="text-[13px] text-[var(--mu)] mt-0.5">
          Examples collected to train the local director model
        </p>
      </div>

      <div className="glass-panel p-5 flex flex-col gap-3">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <div className="inline-flex items-center gap-2 text-[12px] text-[var(--mu)]">
            <span className="tally" data-state={statusTally} aria-hidden="true" />
            <span>{statusLabel}</span>
          </div>
          {sessionDelta > 0 && (
            <span className="timecode text-[11px] text-[var(--ok)]">+{sessionDelta.toLocaleString()} since you opened this page</span>
          )}
        </div>
        <div className="flex items-baseline gap-1.5 flex-wrap">
          <span className="figure">
            {qData ? <CountUp value={totalRecords} /> : '--'}
          </span>
          <span className="timecode text-[13px] text-[var(--mu)]">
            / {milestoneCap > 0 ? milestoneCap.toLocaleString() : '--'} examples
          </span>
        </div>
        <Progress
          value={totalRecords}
          max={Math.max(1, milestoneCap || targetRecords || 100000)}
          label="Training examples collected"
          color="var(--ac)"
        />
        {usable && (
          <p className="text-[12px] text-[var(--mu)]">
            <CountUp value={usable.usable_total} className="timecode text-[var(--tx)]" /> usable for
            training. The other {leftOutTotal.toLocaleString()} are repeats or not about editing (children&rsquo;s
            stories, writing prompts, rows made from a fixed template), so training leaves them out.
          </p>
        )}
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <Meta
            items={[
              phaseNumber !== null ? `Phase ${phaseNumber}` : null,
              targetRecords > 0 ? `${formatCompactCount(targetRecords)} long-term goal` : null
            ]}
            className="font-mono text-[11px] text-[var(--mu)]"
          />
          {canRaiseCap && (
            <Button
              type="button"
              variant="secondary"
              onClick={() => setConfirmRaiseCap(true)}
              disabled={continueMilestoneMutation.isPending}
            >
              {continueMilestoneMutation.isPending
                ? 'Raising limit...'
                : `Raise limit by ${formatCompactCount(milestoneStep)}`}
            </Button>
          )}
        </div>
      </div>

      <div className="glass-panel p-5 min-w-0">
        <h2 className="text-[15px] font-medium text-[var(--tx)] mb-3">Collected over time</h2>
        <CollectionChart points={qData?.history ?? []} total={totalRecords} usable={usable?.usable_total ?? 0} />
      </div>

      <div className="glass-panel p-5">
        <div className="flex items-baseline justify-between gap-2 flex-wrap mb-3">
          <h2 className="text-[15px] font-medium text-[var(--tx)]">Examples by skill</h2>
          {lastHarvestedItem && (
            <span className="text-[12px] text-[var(--mu)] truncate max-w-[520px]">
              Latest{minutesSinceNew !== null ? ` (${formatAge(minutesSinceNew)} ago)` : ''}: &ldquo;
              {lastHarvestedItem.preview}&rdquo;
            </span>
          )}
        </div>

        {(() => {
          const chartMax = Math.max(500, Math.ceil(maxHouseCount / 500) * 500);
          const gridTicks = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(chartMax * f));
          return (
            <svg viewBox="0 0 600 188" className="w-full h-44 overflow-visible" role="img" aria-label="Training examples per skill">
              {gridTicks.map((val, i) => {
                const y = 150 - (i / 4) * 120;
                return (
                  <g key={i}>
                    <line x1="48" y1={y} x2="575" y2={y} stroke="var(--ln)" strokeDasharray={i === 0 ? undefined : '3 3'} />
                    <text x="42" y={y + 4} textAnchor="end" className="text-[11px] fill-[var(--mu)] font-mono">
                      {val >= 1000 ? `${(val / 1000).toFixed(1)}k` : val}
                    </text>
                  </g>
                );
              })}
              {houseChartData.map((h, idx) => {
                const barH = Math.max(6, Math.min(120, (h.count / chartMax) * 120));
                const x = 100 + idx * 105;
                const y = 150 - barH;
                const isHovered = hoveredHouseIdx === idx;
                return (
                  <g key={h.id} className="cursor-pointer" onMouseEnter={() => setHoveredHouseIdx(idx)}>
                    <rect
                      x={x - 20}
                      y={y}
                      width="40"
                      height={barH}
                      rx="4"
                      fill={isHovered ? 'var(--ac)' : 'var(--mu)'}
                      fillOpacity={isHovered ? 0.85 : 0.28}
                    />
                    <text x={x} y={Math.max(14, y - 8)} textAnchor="middle" className="text-[11px] font-mono fill-[var(--tx)]">
                      {h.count.toLocaleString()}
                    </text>
                    <text x={x} y="174" textAnchor="middle" className="text-[11px] fill-[var(--mu)]">
                      {h.name}
                    </text>
                  </g>
                );
              })}
            </svg>
          );
        })()}

        {hovered && (
          <div className="mt-1 flex items-center justify-between flex-wrap gap-2 px-3 py-2 glass-subcard text-[12px]">
            <span className="font-medium text-[var(--tx)]">{hovered.name}</span>
            <Meta
              items={[
                `${hovered.count.toLocaleString()} / ${houseMilestoneTarget.toLocaleString()} this phase`,
                hovered.usableCount !== undefined ? `${hovered.usableCount.toLocaleString()} usable` : null,
                `${hovered.pct}%`,
                `${hovered.openSubRooms} topics still collecting`
              ]}
              className="timecode text-[11px] text-[var(--mu)]"
            />
          </div>
        )}
      </div>

      <ConfirmDialog
        isOpen={confirmRaiseCap}
        title={`Raise the limit by ${formatCompactCount(milestoneStep)} examples?`}
        description="The collector keeps running in the background until it reaches the new limit. It pauses while videos render."
        confirmLabel="Raise limit"
        onConfirm={() => {
          continueMilestoneMutation.mutate();
          setConfirmRaiseCap(false);
        }}
        onCancel={() => setConfirmRaiseCap(false)}
      />
    </div>
  );
}
