import { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  useJobs,
  useCacheStatus,
  useDeleteJob,
  useHouseQuotas,
  useContinueHarvesterMilestone,
  useLearnedRules,
  useCreateInstantJob,
  useFailsafeStatus,
  useLocalEngines
} from '../api/client';
import { Button, ConfirmDialog, Meta, Progress } from '../components/ui';
import { matchesStyleFilter, resolveStyleMeta } from '../lib/directorStyles';
import {
  Trash2,
  X,
  Plus,
  ChevronRight,
  Download,
  FileText,
  RefreshCw,
  ArrowRight,
  Play
} from 'lucide-react';

interface DashboardProps {
  globalSearch?: string;
}

const FILTER_PILLS = [
  { id: 'all', label: 'All' },
  { id: 'ready', label: 'Awaiting review' },
  { id: 'u1_documentary', label: 'U1 Archival doc' },
  { id: 'u2_cinema', label: 'U2 Cinema' },
  { id: 'u3_motion_ui', label: 'U3 Motion UI' },
  { id: 'u4_explainer_2d', label: 'U4 2D sketch' },
  { id: '9:16', label: '9:16' },
  { id: '16:9', label: '16:9' }
];

function formatJobStage(stage?: string, status?: string): string {
  const raw = String(stage || status || 'QUEUED').toUpperCase();
  if (raw === 'QC1') return 'QC1 review';
  if (raw === 'READY_TO_PUBLISH') return 'Ready to publish';
  if (raw === 'PUBLISHED') return 'Published';
  if (raw === 'COMPLETED') return 'Completed';
  if (raw === 'SCRIPT' || raw === 'RESEARCH' || raw === 'IDEA') return 'Writing script';
  if (raw === 'AUDIO') return 'Mixing audio';
  if (raw === 'PLATES') return 'Rendering plates';
  if (raw === 'VIDEO' || raw === 'FFMPEG') return 'Encoding MP4';
  if (raw === 'CANCELLED') return 'Cancelled';
  if (raw === 'FAILED' || raw === 'ERROR') return 'Failed';
  return raw.charAt(0) + raw.slice(1).toLowerCase().replace(/_/g, ' ');
}

function parseSecondsEstimate(job: any): number {
  const videoAsset = job.assets?.find((a: any) => a.type === 'VIDEO' || a.type === 'video');
  if (videoAsset?.metadata?.duration && Number.isFinite(Number(videoAsset.metadata.duration))) {
    return Number(videoAsset.metadata.duration);
  }
  const durStr = String(job.config?.duration || '45s').trim().toLowerCase();
  const num = parseFloat(durStr.replace(/[^0-9.]/g, '')) || 45;
  return durStr.includes('m') ? num * 60 : num;
}

export default function Dashboard({ globalSearch = '' }: DashboardProps) {
  const navigate = useNavigate();
  const { data: jobs = [], refetch: refetchJobs } = useJobs();
  const { data: cache } = useCacheStatus();
  const { data: houseQuotas } = useHouseQuotas();
  const { data: learnedRulesData } = useLearnedRules();
  const { data: failsafeStatus } = useFailsafeStatus();
  const { data: localEnginesData } = useLocalEngines();
  const deleteJobMutation = useDeleteJob();
  const createInstantMutation = useCreateInstantJob();
  const continueMilestoneMutation = useContinueHarvesterMilestone();
  const initialRecordCountRef = useRef<number | null>(null);

  const [activeFilter, setActiveFilter] = useState<string>('all');
  const [localSearch, setLocalSearch] = useState<string>('');
  const [hoveredHouseIdx, setHoveredHouseIdx] = useState<number>(1);
  const [quickTopic, setQuickTopic] = useState<string>('');
  const [quickStyle, setQuickStyle] = useState<string>('u1_documentary');
  const [jobPendingDelete, setJobPendingDelete] = useState<any | null>(null);

  useEffect(() => {
    setLocalSearch(globalSearch);
  }, [globalSearch]);

  useEffect(() => {
    const handler = (e: any) => setLocalSearch(e.detail || '');
    window.addEventListener('cf-global-search', handler);
    return () => window.removeEventListener('cf-global-search', handler);
  }, []);

  const activeJobs = jobs.filter(
    (j: any) =>
      (j.status === 'RUNNING' || j.status === 'PENDING' || j.status === 'QUEUED') &&
      j.current_stage !== 'QC1' &&
      j.current_stage !== 'READY_TO_PUBLISH' &&
      j.current_stage !== 'PUBLISHED' &&
      j.current_stage !== 'COMPLETED'
  );
  const qcJobs = jobs.filter(
    (j: any) =>
      j.status === 'AWAITING_APPROVAL' ||
      j.current_stage === 'QC1'
  );
  const finishedJobs = jobs.filter(
    (j: any) =>
      j.status === 'COMPLETED' ||
      j.status === 'PUBLISHED' ||
      j.current_stage === 'QC1' ||
      j.current_stage === 'READY_TO_PUBLISH' ||
      j.assets?.some((a: any) => a.type === 'VIDEO' || a.type === 'video')
  );

  const totalRenderedMinutes = (
    finishedJobs.reduce((acc: number, j: any) => acc + parseSecondsEstimate(j), 0) / 60
  ).toFixed(1);

  const sparkEngine = localEnginesData?.engines?.find((e) => e.id === 'spark_gguf');

  const qData = houseQuotas?.data;
  const totalHarvesterRecords = qData?.total_records ?? 0;
  const targetHarvesterRecords = qData?.target_total ?? 0;
  const currentMilestoneCap = qData?.current_milestone_cap ?? 0;
  const milestoneStep = qData?.milestone_step ?? 1;
  const milestoneStatus = qData?.milestone_status ?? 'IDLE';
  const isHarvesterLive = Boolean(qData?.harvester_active);
  const isPausedForRender =
    Boolean(qData?.render_lock_active) || milestoneStatus === 'PAUSED_FOR_ACTIVE_RENDER';
  const lastHarvestedItem = qData?.last_harvested_item ?? null;
  const formatCompactCount = (n: number) =>
    n >= 1_000_000
      ? `${(n / 1_000_000).toFixed(n % 1_000_000 === 0 ? 0 : 1)}M`
      : n >= 1_000
      ? `${Math.round(n / 1_000)}k`
      : String(n);
  const housesMap = qData?.houses || {};
  const learnedRules = learnedRulesData?.rules || [];

  if (initialRecordCountRef.current === null && totalHarvesterRecords > 0) {
    initialRecordCountRef.current = totalHarvesterRecords;
  }
  const sessionDelta =
    initialRecordCountRef.current !== null
      ? Math.max(0, totalHarvesterRecords - initialRecordCountRef.current)
      : 0;

  const houseMilestoneTarget = Math.max(1, Math.round(currentMilestoneCap / 5));
  const houseDefs = [
    { key: 'HOUSE_1_HOOK_PSYCHOLOGY', id: 'HOUSE_1', short: 'H1', name: 'Hook psychology' },
    { key: 'HOUSE_2_SCREENWRITER_ARC', id: 'HOUSE_2', short: 'H2', name: 'Screenwriter arc' },
    { key: 'HOUSE_3_VISUAL_DIRECTOR', id: 'HOUSE_3', short: 'H3', name: 'Visual director' },
    { key: 'HOUSE_4_SOUND_AND_CUT_EDITOR', id: 'HOUSE_4', short: 'H4', name: 'Sound & cut' },
    { key: 'HOUSE_5_COPILOT_AND_REFLEXION', id: 'HOUSE_5', short: 'H5', name: 'Learned rules' }
  ];

  const houseChartData = houseDefs.map((hd) => {
    const liveCount = housesMap?.[hd.key]?.count ?? 0;
    const masterHouseTarget = housesMap?.[hd.key]?.target ?? 0;
    const openSubRooms = Object.values(housesMap?.[hd.key]?.sub_rooms || {}).filter(
      (sr: any) => sr?.status === 'OPEN'
    ).length;
    const phasePct =
      currentMilestoneCap > 0
        ? Math.min(100, Number(((liveCount / houseMilestoneTarget) * 100).toFixed(1)))
        : 0;
    return {
      ...hd,
      count: liveCount,
      masterTarget: masterHouseTarget,
      phaseTarget: houseMilestoneTarget,
      openSubRooms,
      retention: phasePct
    };
  });

  const maxHouseCount = Math.max(...houseChartData.map((h) => h.count), 100);

  const filteredJobs = jobs.filter((j: any) => {
    const q = localSearch.trim().toLowerCase();
    const matchesSearch =
      !q ||
      (j.niche || '').toLowerCase().includes(q) ||
      String(j.id).includes(q) ||
      (j.current_stage || '').toLowerCase().includes(q);
    if (!matchesSearch) return false;

    if (activeFilter === 'all') return true;
    const cfg = j.config || {};
    if (activeFilter === '9:16') return (cfg.format || '9:16') === '9:16';
    if (activeFilter === '16:9') return cfg.format === '16:9';
    if (activeFilter === 'ready') {
      return j.current_stage === 'QC1' || j.status === 'AWAITING_APPROVAL';
    }
    return matchesStyleFilter(cfg.unified_style || cfg.genre || 'u1_documentary', activeFilter);
  });

  const latestExportableJob = finishedJobs[0] || jobs[0];
  const spotlightQcJob = qcJobs[0] || null;

  const handleExportZip = () => {
    if (!latestExportableJob) {
      navigate('/create');
      return;
    }
    window.open(`/api/jobs/${latestExportableJob.id}/export`, '_blank');
  };

  const handleQuickLaunch = () => {
    const topicToRun = quickTopic.trim();
    if (!topicToRun) {
      navigate('/create');
      return;
    }
    const sMeta = resolveStyleMeta(quickStyle);
    createInstantMutation.mutate(
      {
        topic: topicToRun,
        genre: quickStyle,
        aspect_ratio: '9:16',
        duration: '45s',
        style_preset: sMeta.defaultPreset || 'Dark Documentary',
        voice: 'en-US-AndrewMultilingualNeural'
      },
      {
        onSuccess: () => {
          setQuickTopic('');
          refetchJobs();
          navigate('/pipeline');
        }
      }
    );
  };

  const harvesterTallyState: 'live' | 'warn' | 'ok' =
    isHarvesterLive && !isPausedForRender
      ? 'live'
      : isPausedForRender || milestoneStatus === 'PAUSED_AT_100K_CHECKPOINT'
      ? 'warn'
      : 'ok';

  const phaseNumber =
    currentMilestoneCap > 0
      ? Math.max(1, Math.round(currentMilestoneCap / Math.max(1, milestoneStep)))
      : null;

  return (
    <div className="flex flex-col gap-5 pb-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-base font-medium text-[var(--tx)]">Overview</h1>
          <p className="text-[13px] text-[var(--mu)] mt-0.5">
            Active renders, review queue, and training corpus progress
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button type="button" variant="secondary" onClick={() => refetchJobs()}>
            <RefreshCw size={13} className="text-[var(--mu)]" />
            <span>Refresh</span>
          </Button>
          <Button type="button" variant="primary" onClick={() => navigate('/create')}>
            <Plus size={14} />
            <span>Create video</span>
          </Button>
        </div>
      </div>

      {failsafeStatus?.sqlite_wal_full_sync === false && (
        <div role="alert" className="glass-panel px-4 py-2.5 text-[13px] text-[var(--wa)] flex items-center justify-between gap-3">
          <span className="flex items-center gap-2">
            <span className="tally" data-state="warn" aria-hidden="true" />
            <span>SQLite WAL full-sync check needs attention. Review storage settings before long renders.</span>
          </span>
          <Button type="button" variant="secondary" onClick={() => navigate('/settings')}>
            Open Settings
          </Button>
        </div>
      )}

      {/* Needs review banner whenever a cut is waiting in QC1 */}
      {spotlightQcJob && (
        <div className="glass-panel p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-[var(--ac)]">
          <div className="flex items-center gap-3.5 min-w-0">
            <div className="relative w-16 h-11 rounded iridescent-card-crime overflow-hidden shrink-0 flex items-center justify-center">
              <img
                src={`/output/thumb_${spotlightQcJob.id}_v1_16x9.jpg`}
                alt=""
                className="w-full h-full object-cover"
                onError={(e) => {
                  (e.currentTarget as HTMLImageElement).style.display = 'none';
                }}
              />
              <Play size={12} className="text-white absolute" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2 text-xs text-[var(--mu)]">
                <span className="tally" data-state="warn" aria-hidden="true" />
                <span>
                  {qcJobs.length === 1
                    ? '1 cut awaiting QC1 review'
                    : `${qcJobs.length} cuts awaiting QC1 review`}
                </span>
              </div>
              <div className="text-[14px] font-medium text-[var(--tx)] truncate mt-0.5">
                {spotlightQcJob.niche}
              </div>
              <Meta
                className="font-mono text-[11px] text-[var(--mu)] mt-0.5"
                items={[
                  `Job #${spotlightQcJob.id}`,
                  spotlightQcJob.config?.format || '9:16',
                  resolveStyleMeta(spotlightQcJob.config?.unified_style || spotlightQcJob.config?.genre).shortLabel
                ]}
              />
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {qcJobs.length > 1 && (
              <Button type="button" variant="secondary" onClick={() => navigate('/pipeline')}>
                View all ({qcJobs.length})
              </Button>
            )}
            <Button
              type="button"
              variant="primary"
              onClick={() => navigate(`/qc1/${spotlightQcJob.id}`)}
            >
              <span>Review cut</span>
              <ArrowRight size={14} />
            </Button>
          </div>
        </div>
      )}

      {/* 3-column studio summary */}
      <div className="glass-panel p-5 grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* 1. Harvester corpus (primary figure) */}
        <div className="flex flex-col justify-between min-w-0">
          <div className="flex items-center justify-between gap-2">
            <div className="inline-flex items-center gap-2 text-[12px] text-[var(--mu)]">
              <span className="tally" data-state={harvesterTallyState} aria-hidden="true" />
              <span>5-house training corpus</span>
            </div>
            {sessionDelta > 0 && (
              <span className="timecode text-[11px] text-[var(--ok)]">
                +{sessionDelta.toLocaleString()} this session
              </span>
            )}
          </div>

          <div className="flex items-baseline gap-1.5 mt-1.5 flex-wrap">
            <span className="timecode text-2xl font-medium text-[var(--tx)]">
              {qData ? totalHarvesterRecords.toLocaleString() : '--'}
            </span>
            <span className="timecode text-[13px] text-[var(--mu)]">
              / {currentMilestoneCap > 0 ? currentMilestoneCap.toLocaleString() : '--'}
            </span>
          </div>

          <Progress
            value={totalHarvesterRecords}
            max={Math.max(1, currentMilestoneCap || targetHarvesterRecords || 100000)}
            label="5-house training corpus progress"
            color="var(--ac)"
            className="mt-2.5"
          />

          <div className="flex items-center justify-between gap-2 mt-1.5 flex-wrap text-[12px] text-[var(--mu)]">
            <Meta
              items={[
                phaseNumber !== null ? `Phase ${phaseNumber}` : 'Phase --',
                targetHarvesterRecords > 0
                  ? `${formatCompactCount(targetHarvesterRecords)} total target`
                  : null
              ]}
              className="font-mono text-[11px]"
            />
            {(milestoneStatus === 'PAUSED_AT_100K_CHECKPOINT' ||
              (currentMilestoneCap > 0 && totalHarvesterRecords >= currentMilestoneCap)) && (
              <button
                type="button"
                onClick={() => continueMilestoneMutation.mutate()}
                disabled={continueMilestoneMutation.isPending}
                className="px-2 py-0.5 rounded bg-[var(--ac)] text-white text-[11px] font-medium hover:bg-[var(--ac2)] transition-colors cursor-pointer disabled:opacity-40"
              >
                {continueMilestoneMutation.isPending ? 'Advancing...' : 'Next milestone'}
              </button>
            )}
          </div>
        </div>

        {/* 2. Production output & local brain */}
        <div className="flex flex-col justify-between md:border-l md:pl-6 border-[var(--ln)]">
          <span className="text-[12px] text-[var(--mu)]">Completed output</span>
          <div className="flex items-baseline gap-2 mt-1">
            <span className="timecode text-2xl font-medium text-[var(--tx)]">
              {cache?.output_count ?? finishedJobs.length}
            </span>
            <span className="text-[13px] text-[var(--mu)]">
              renders ({totalRenderedMinutes} min)
            </span>
          </div>
          <div className="text-[12px] text-[var(--mu)] mt-1.5 flex items-center gap-2">
            <span
              className="tally"
              data-state={sparkEngine?.state === 'ready' ? 'ok' : 'warn'}
              aria-hidden="true"
            />
            <span className="truncate">
              {sparkEngine ? `Local brain: ${sparkEngine.detail}` : 'Local Spark-X2.5-4B'}
            </span>
          </div>
        </div>

        {/* 3. Queue & review status */}
        <div className="flex flex-col justify-between md:border-l md:pl-6 border-[var(--ln)]">
          <span className="text-[12px] text-[var(--mu)]">Render &amp; review queue</span>
          <div className="flex items-baseline gap-2 mt-1">
            <span className="timecode text-2xl font-medium text-[var(--tx)]">
              {qcJobs.length}
            </span>
            <span className="text-[13px] text-[var(--mu)]">awaiting QC1</span>
          </div>
          <div className="flex items-center justify-between gap-2 mt-1.5 text-[12px] text-[var(--mu)]">
            <Meta
              items={[
                `${activeJobs.length} encoding`,
                `${learnedRules.length} learned rules`
              ]}
            />
            <button
              type="button"
              onClick={() => navigate('/pipeline')}
              className="text-xs font-medium text-[var(--ac)] hover:underline cursor-pointer"
            >
              Open queue
            </button>
          </div>
        </div>
      </div>

      {/* Primary visual moment: Harvester volume by house (2/3) + Latest cut & quick create (1/3) */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="glass-panel p-5 lg:col-span-2 flex flex-col justify-between">
          <div className="flex items-start justify-between gap-3 mb-4 flex-wrap">
            <div className="min-w-0">
              <div className="flex items-baseline gap-2.5 flex-wrap">
                <h2 className="text-[15px] font-medium text-[var(--tx)]">
                  Corpus distribution by house
                </h2>
                <span className="timecode text-[12px] text-[var(--mu)]">
                  {phaseNumber !== null ? `Phase ${phaseNumber}` : 'Phase --'} (
                  {currentMilestoneCap.toLocaleString()} cap)
                </span>
              </div>
              <div className="text-[12px] text-[var(--mu)] mt-0.5">
                {lastHarvestedItem ? (
                  <Meta
                    items={[
                      <span key="label">Latest sample</span>,
                      <span key="house" className="font-mono text-[11px] text-[var(--tx)]">
                        {lastHarvestedItem.house.replace('HOUSE_', 'H').split('_')[0]}
                      </span>,
                      <span key="room" className="font-mono text-[11px]">
                        {lastHarvestedItem.sub_room}
                      </span>,
                      <span key="preview" className="truncate max-w-[360px] inline-block align-bottom">
                        &ldquo;{lastHarvestedItem.preview}&rdquo;
                      </span>
                    ]}
                  />
                ) : (
                  <span>Synced from local training store</span>
                )}
              </div>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              {currentMilestoneCap < targetHarvesterRecords && (
                <button
                  type="button"
                  onClick={() => continueMilestoneMutation.mutate()}
                  disabled={continueMilestoneMutation.isPending}
                  className="px-2.5 h-7 rounded-md text-[12px] font-medium border border-[var(--input-border)] bg-[var(--gl2)] hover:bg-[var(--row-hover)] text-[var(--tx)] cursor-pointer transition-colors disabled:opacity-40"
                >
                  +{formatCompactCount(milestoneStep)} cap
                </button>
              )}
              <div className="inline-flex items-center gap-2 px-2.5 h-7 rounded-md bg-[var(--gl2)] text-[12px] text-[var(--mu)]">
                <span className="tally" data-state={harvesterTallyState} aria-hidden="true" />
                <span>
                  {milestoneStatus === 'PAUSED_AT_100K_CHECKPOINT'
                    ? 'Checkpoint reached'
                    : isPausedForRender
                    ? 'Paused for render'
                    : isHarvesterLive
                    ? 'Harvesting'
                    : 'Idle'}
                </span>
              </div>
            </div>
          </div>

          <div className="relative w-full pt-2">
            {(() => {
              const chartMax = Math.max(500, Math.ceil(maxHouseCount / 500) * 500);
              const gridTicks = [0, 0.25, 0.5, 0.75, 1].map((f) => Math.round(chartMax * f));
              const pts = houseChartData.map((h, idx) => {
                const barH = Math.max(6, Math.min(120, (h.count / chartMax) * 120));
                return {
                  x: 100 + idx * 105,
                  y: 150 - barH,
                  barH,
                  h
                };
              });

              return (
                <svg viewBox="0 0 600 188" className="w-full h-44 overflow-visible">
                  {gridTicks.map((val, i) => {
                    const y = 150 - (i / 4) * 120;
                    return (
                      <g key={i}>
                        <line
                          x1="48"
                          y1={y}
                          x2="575"
                          y2={y}
                          stroke="var(--ln)"
                          strokeDasharray={i === 0 ? undefined : '3 3'}
                        />
                        <text
                          x="42"
                          y={y + 4}
                          textAnchor="end"
                          className="text-[11px] fill-[var(--mu)] font-mono"
                        >
                          {val >= 1000 ? `${(val / 1000).toFixed(1)}k` : val}
                        </text>
                      </g>
                    );
                  })}

                  {pts.map(({ x, y, barH, h }, idx) => {
                    const isHovered = hoveredHouseIdx === idx;
                    return (
                      <g
                        key={h.id}
                        className="cursor-pointer"
                        onMouseEnter={() => setHoveredHouseIdx(idx)}
                      >
                        <rect
                          x={x - 20}
                          y={y}
                          width="40"
                          height={barH}
                          rx="4"
                          fill={isHovered ? 'var(--ac)' : 'var(--mu)'}
                          fillOpacity={isHovered ? 0.85 : 0.28}
                        />
                        <text
                          x={x}
                          y={Math.max(14, y - 8)}
                          textAnchor="middle"
                          className="text-[11px] font-mono fill-[var(--tx)]"
                        >
                          {h.count.toLocaleString()}
                        </text>
                        <text
                          x={x}
                          y="174"
                          textAnchor="middle"
                          className="text-[11px] font-mono fill-[var(--mu)]"
                        >
                          {h.short}
                        </text>
                      </g>
                    );
                  })}
                </svg>
              );
            })()}

            {houseChartData[hoveredHouseIdx] && (
              <div className="mt-1 flex items-center justify-between flex-wrap gap-2 px-3 py-2 glass-subcard text-[12px]">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-[11px] text-[var(--ac)]">
                    {houseChartData[hoveredHouseIdx].short}
                  </span>
                  <span className="font-medium text-[var(--tx)]">
                    {houseChartData[hoveredHouseIdx].name}
                  </span>
                </div>
                <Meta
                  items={[
                    <span key="count">
                      <span className="text-[var(--tx)]">
                        {houseChartData[hoveredHouseIdx].count.toLocaleString()}
                      </span>{' '}
                      / {houseChartData[hoveredHouseIdx].phaseTarget.toLocaleString()} phase cap
                    </span>,
                    <span key="pct" className="text-[var(--ok)]">
                      {houseChartData[hoveredHouseIdx].retention}%
                    </span>,
                    <span key="rooms">
                      {houseChartData[hoveredHouseIdx].openSubRooms} open sub-rooms
                    </span>
                  ]}
                  className="timecode text-[11px] text-[var(--mu)]"
                />
              </div>
            )}
          </div>
        </div>

        {/* Latest cut & quick actions */}
        <div className="glass-panel p-5 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between">
            <h2 className="text-[15px] font-medium text-[var(--tx)]">Latest cut</h2>
            <button
              type="button"
              onClick={() => navigate('/vault')}
              className="text-xs text-[var(--mu)] hover:text-[var(--tx)] cursor-pointer"
            >
              Open Vault
            </button>
          </div>

          {latestExportableJob ? (
            <div
              onClick={() => navigate(`/qc1/${latestExportableJob.id}`)}
              className="glass-subcard p-3 flex items-center justify-between gap-3 cursor-pointer group"
            >
              <div className="flex items-center gap-3 min-w-0">
                <div className="relative w-14 h-10 rounded iridescent-card-crime overflow-hidden shrink-0 flex items-center justify-center">
                  <img
                    src={`/output/thumb_${latestExportableJob.id}_v1_16x9.jpg`}
                    alt=""
                    className="w-full h-full object-cover"
                    onError={(e) => {
                      (e.currentTarget as HTMLImageElement).style.display = 'none';
                    }}
                  />
                  <Play size={11} className="text-white absolute" />
                </div>
                <div className="min-w-0">
                  <div className="text-[13px] font-medium text-[var(--tx)] truncate">
                    {latestExportableJob.niche}
                  </div>
                  <Meta
                    items={[
                      `#${latestExportableJob.id}`,
                      latestExportableJob.config?.format || '9:16',
                      formatJobStage(latestExportableJob.current_stage, latestExportableJob.status)
                    ]}
                    className="timecode text-[11px] text-[var(--mu)]"
                  />
                </div>
              </div>
              <ArrowRight
                size={14}
                className="text-[var(--mu)] group-hover:text-[var(--tx)] transition-colors shrink-0"
              />
            </div>
          ) : (
            <div className="glass-subcard p-4 text-xs text-[var(--mu)]">
              No rendered videos yet. Start a topic below or open Create.
            </div>
          )}

          <div className="flex flex-col gap-2">
            <button
              type="button"
              onClick={handleExportZip}
              className="w-full glass-subcard px-3 py-2.5 flex items-center justify-between gap-3 cursor-pointer text-left"
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <Download size={15} className="text-[var(--mu)] shrink-0" />
                <div className="min-w-0">
                  <div className="text-[13px] font-medium text-[var(--tx)]">
                    Export publish bundle (ZIP)
                  </div>
                  <div className="text-[12px] text-[var(--mu)]">
                    {latestExportableJob
                      ? `Job #${latestExportableJob.id}: MP4, covers, chapters, and SRT`
                      : 'MP4, covers, chapters, and SRT'}
                  </div>
                </div>
              </div>
              <ChevronRight size={15} className="text-[var(--mu)] shrink-0" />
            </button>

            <button
              type="button"
              onClick={() => navigate('/vault')}
              className="w-full glass-subcard px-3 py-2.5 flex items-center justify-between gap-3 cursor-pointer text-left"
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <FileText size={15} className="text-[var(--mu)] shrink-0" />
                <div className="min-w-0">
                  <div className="text-[13px] font-medium text-[var(--tx)]">Learned editorial rules</div>
                  <div className="text-[12px] text-[var(--mu)]">
                    {learnedRules.length} rules applied automatically to new scripts
                  </div>
                </div>
              </div>
              <ChevronRight size={15} className="text-[var(--mu)] shrink-0" />
            </button>
          </div>
        </div>
      </div>

      {/* Bottom row: Recent jobs table (2/3) + Quick create (1/3) */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="glass-panel p-5 lg:col-span-2 flex flex-col justify-between gap-3">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div className="flex items-center gap-2 flex-wrap">
              <h2 className="text-[15px] font-medium text-[var(--tx)]">Recent jobs</h2>
              <span className="timecode text-[12px] text-[var(--mu)]">
                {filteredJobs.length}
              </span>
              {localSearch && (
                <button
                  type="button"
                  onClick={() => {
                    setLocalSearch('');
                    window.dispatchEvent(new CustomEvent('cf-global-search', { detail: '' }));
                  }}
                  className="inline-flex items-center gap-1 px-2 h-6 rounded bg-[var(--gl2)] text-xs text-[var(--tx)] cursor-pointer"
                >
                  <span>&ldquo;{localSearch}&rdquo;</span>
                  <X size={12} />
                </button>
              )}
            </div>

            <div className="pill-row-balance items-center gap-1">
              {FILTER_PILLS.map((pill) => {
                const isSelected = activeFilter === pill.id;
                return (
                  <button
                    key={pill.id}
                    type="button"
                    onClick={() => setActiveFilter(pill.id)}
                    className={`px-2 h-6 rounded text-[11px] font-medium transition-colors cursor-pointer ${
                      isSelected
                        ? 'bg-[var(--ac)] text-white'
                        : 'bg-[var(--gl2)] text-[var(--mu)] hover:text-[var(--tx)]'
                    }`}
                  >
                    {pill.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div
            role="region"
            aria-label="Recent jobs"
            tabIndex={0}
            className="studio-table-region"
          >
            <table className="w-full text-left border-collapse">
              <thead className="bg-[var(--table-head)]">
                <tr className="border-b border-[var(--ln)] text-[12px] font-medium text-[var(--mu)]">
                  <th scope="col" className="py-2 pr-3 font-medium">Topic</th>
                  <th scope="col" className="py-2 px-3 font-medium">Status</th>
                  <th scope="col" className="py-2 px-3 font-medium">Style &amp; ratio</th>
                  <th scope="col" className="py-2 pl-3 text-right font-medium">Updated</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--ln)] text-[13px]">
                {filteredJobs.slice(0, 7).map((job: any) => {
                  const isFailed = job.status === 'FAILED';
                  const isReady =
                    job.current_stage === 'QC1' ||
                    job.current_stage === 'READY_TO_PUBLISH' ||
                    job.status === 'COMPLETED' ||
                    job.status === 'PUBLISHED';
                  const createdDate = job.created_at ? new Date(job.created_at) : new Date();
                  const timeStr = createdDate.toLocaleTimeString([], {
                    hour: '2-digit',
                    minute: '2-digit'
                  });
                  const sMeta = resolveStyleMeta(job.config?.unified_style || job.config?.genre);

                  return (
                    <tr
                      key={job.id}
                      onClick={() => navigate(`/qc1/${job.id}`)}
                      className="cursor-pointer transition-colors hover:bg-[var(--row-hover)]"
                    >
                      <td className="py-2.5 pr-3 font-normal text-[var(--tx)] flex items-center gap-2.5">
                        <div className="relative w-9 h-6 rounded iridescent-card-crime overflow-hidden shrink-0 flex items-center justify-center">
                          <img
                            src={`/output/thumb_${job.id}_v1_16x9.jpg`}
                            alt=""
                            className="w-full h-full object-cover"
                            onError={(e) => {
                              (e.currentTarget as HTMLImageElement).style.display = 'none';
                            }}
                          />
                        </div>
                        <span className="truncate max-w-[240px]">{job.niche}</span>
                      </td>
                      <td className="py-2.5 px-3">
                        <span className="inline-flex items-center gap-2 text-[12px] text-[var(--tx)]">
                          <span
                            className="tally"
                            data-state={isFailed ? 'warn' : isReady ? 'ok' : 'live'}
                            aria-hidden="true"
                          />
                          <span>{formatJobStage(job.current_stage, job.status)}</span>
                        </span>
                      </td>
                      <td className="py-2.5 px-3">
                        <Meta
                          items={[job.config?.format || '9:16', sMeta.shortLabel]}
                          className="font-mono text-[11px] text-[var(--mu)]"
                        />
                      </td>
                      <td className="py-2.5 pl-3 text-right timecode text-[11px]">
                        <div className="flex items-center justify-end gap-1">
                          <span className="text-[var(--mu)] mr-1">{timeStr}</span>
                          <button
                            type="button"
                            aria-label={`Export ZIP bundle for job ${job.id}`}
                            onClick={(e) => {
                              e.stopPropagation();
                              window.open(`/api/jobs/${job.id}/export`, '_blank');
                            }}
                            className="w-7 h-7 grid place-items-center rounded hover:bg-[var(--gl2)] text-[var(--mu)] hover:text-[var(--tx)] transition-colors cursor-pointer"
                            title="Export ZIP bundle"
                          >
                            <Download size={14} />
                          </button>
                          <button
                            type="button"
                            aria-label={`Delete job ${job.id}`}
                            onClick={(e) => {
                              e.stopPropagation();
                              setJobPendingDelete(job);
                            }}
                            className="w-7 h-7 grid place-items-center rounded hover:bg-red-500/10 text-[var(--mu)] hover:text-[var(--er)] transition-colors cursor-pointer"
                            title="Delete job"
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
                {filteredJobs.length === 0 && (
                  <tr>
                    <td colSpan={4} className="py-8 text-center text-[13px] text-[var(--mu)]">
                      No jobs match this filter
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          <ConfirmDialog
            isOpen={Boolean(jobPendingDelete)}
            title={jobPendingDelete ? `Delete video #${jobPendingDelete.id}?` : 'Delete video?'}
            description={
              jobPendingDelete
                ? `Remove "${jobPendingDelete.niche}" from the studio history?`
                : 'Remove this video from the studio history?'
            }
            confirmLabel="Delete video"
            onConfirm={() => {
              if (jobPendingDelete) {
                deleteJobMutation.mutate(jobPendingDelete.id);
              }
              setJobPendingDelete(null);
            }}
            onCancel={() => setJobPendingDelete(null)}
          />
        </div>

        {/* Quick create */}
        <div className="glass-panel p-5 flex flex-col justify-between gap-4">
          <div>
            <h2 className="text-[15px] font-medium text-[var(--tx)]">Quick create</h2>
            <p className="text-[13px] text-[var(--mu)] mt-1">
              Start a 45s vertical render directly, or open Create for full voice, grade, and script controls
            </p>
          </div>

          <div className="flex flex-col gap-2.5">
            <input
              type="text"
              value={quickTopic}
              onChange={(e) => setQuickTopic(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  if (e.nativeEvent.isComposing || (e.nativeEvent as any).keyCode === 229) return;
                  handleQuickLaunch();
                }
              }}
              placeholder="Topic, e.g. Project Azorian"
              aria-label="Video topic"
              className="glass-input w-full px-3 h-8 text-[13px]"
            />
            <div className="grid grid-cols-2 gap-1.5">
              {[
                { id: 'u1_documentary', label: 'U1 Archival doc' },
                { id: 'u3_motion_ui', label: 'U3 Motion UI' },
                { id: 'u4_explainer_2d', label: 'U4 2D sketch' },
                { id: 'u2_cinema', label: 'U2 Cinema' }
              ].map((st) => {
                const selected = quickStyle === st.id;
                return (
                  <button
                    key={st.id}
                    type="button"
                    onClick={() => setQuickStyle(st.id)}
                    className={`px-2.5 h-7 rounded-md text-[12px] font-medium cursor-pointer border transition-colors text-left truncate ${
                      selected
                        ? 'border-[var(--ac)] bg-[var(--ac-soft)] text-[var(--tx)]'
                        : 'border-[var(--ln)] bg-[var(--gl2)] text-[var(--mu)] hover:text-[var(--tx)]'
                    }`}
                  >
                    {st.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex items-center justify-between gap-2 pt-1">
            <Button
              type="button"
              variant="primary"
              className="flex-1 justify-center"
              onClick={handleQuickLaunch}
              disabled={createInstantMutation.isPending}
            >
              {createInstantMutation.isPending
                ? 'Starting...'
                : quickTopic.trim()
                ? 'Render 45s short'
                : 'Open Create'}
            </Button>
            <Button
              type="button"
              variant="secondary"
              onClick={() => navigate('/create')}
              title="Open full Create workspace"
            >
              All options
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
