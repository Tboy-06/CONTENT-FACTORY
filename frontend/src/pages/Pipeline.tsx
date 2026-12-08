import { useState, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Trash2,
  Plus,
  Download,
  ExternalLink,
  Search,
  X,
  Package,
  Cpu,
  RefreshCw,
  RotateCcw,
  Square,
  AlertCircle
} from 'lucide-react';
import {
  useJobs,
  useDeleteJob,
  useClearAllJobs,
  useRenderFullDocumentary,
  useCancelJob,
  useRetryJob
} from '../api/client';
import { Tabs, Badge, Button, ConfirmDialog, Progress, Meta } from '../components/ui';
import { resolveStyleMeta } from '../lib/directorStyles';

const STAGE_LANES = [
  {
    id: 'active',
    title: 'Active workers',
    subtitle: 'Intake, script, voice, and FFmpeg',
    stages: ['IDEA', 'QUEUED', 'RESEARCH', 'SCRIPT', 'AUDIO', 'PLATES', 'ART', 'FFMPEG', 'VIDEO'],
    accent: 'var(--ac)'
  },
  {
    id: 'qc1',
    title: 'QC1 review',
    subtitle: 'Ready for storyboard inspection',
    stages: ['QC1', 'AWAITING_APPROVAL'],
    accent: 'var(--wa)'
  },
  {
    id: 'completed',
    title: 'Completed',
    subtitle: 'Exportable MP4 and ZIP packages',
    stages: ['QC2', 'READY_TO_PUBLISH', 'PUBLISHED', 'COMPLETED'],
    accent: 'var(--ok)'
  }
];

const STAGE_ACRONYMS = new Set([
  'QC',
  'QC1',
  'QC2',
  'MP4',
  'SRT',
  'TTS',
  'API',
  'ZIP'
]);

function formatStageLabel(raw?: string, fallback = 'Running'): string {
  const cleaned = String(raw || '').replace(/_/g, ' ').trim();
  if (!cleaned) return fallback;
  return cleaned
    .split(/\s+/)
    .map((word, idx) => {
      const upper = word.toUpperCase();
      if (upper === 'FFMPEG') return 'FFmpeg';
      if (STAGE_ACRONYMS.has(upper)) return upper;
      const lower = word.toLowerCase();
      return idx === 0 ? lower.charAt(0).toUpperCase() + lower.slice(1) : lower;
    })
    .join(' ');
}

function formatVoiceShort(v?: string) {
  if (!v) return 'Andrew';
  if (v === 'am_michael' || v.includes('kokoro')) return 'Kokoro Michael';
  const seg = String(v).split('-')[2];
  return seg ? seg.replace('MultilingualNeural', '').replace('Neural', '') : v;
}

function getJobProgress(job: any) {
  const st = String(job?.current_stage || '').toUpperCase();
  if (['READY_TO_PUBLISH', 'PUBLISHED', 'COMPLETED', 'QC2'].includes(st) || job?.status === 'COMPLETED') {
    return 100;
  }
  if (st === 'QC1' || job?.status === 'AWAITING_APPROVAL') return 88;
  if (['FFMPEG', 'VIDEO'].includes(st)) return 72;
  if (['PLATES', 'ART'].includes(st)) return 52;
  if (st === 'AUDIO') return 35;
  if (st === 'SCRIPT') return 20;
  return 12;
}

function resolveVideoUrl(job: any): string | null {
  const videoAsset = job?.assets?.find((a: any) => a.type === 'VIDEO' || a.type === 'video');
  const meta = videoAsset?.metadata || {};
  if (meta.video_url) return meta.video_url;
  if (videoAsset?.path) return `/output/${String(videoAsset.path).split(/[\\/]/).pop()}`;
  return null;
}

function isJobActive(job: any): boolean {
  const st = String(job?.status || '').toUpperCase();
  const stage = String(job?.current_stage || '').toUpperCase();
  return (
    (st === 'RUNNING' || st === 'PENDING' || st === 'QUEUED') &&
    !['QC1', 'QC2', 'READY_TO_PUBLISH', 'PUBLISHED', 'COMPLETED'].includes(stage)
  );
}

export default function Pipeline() {
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState('Stage board');
  const [stageFilter, setStageFilter] = useState<string>('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedJobId, setSelectedJobId] = useState<number | null>(null);
  const [isConfirmClearOpen, setIsConfirmClearOpen] = useState(false);
  const [jobPendingDelete, setJobPendingDelete] = useState<any | null>(null);

  const { data: jobs = [], isLoading, isError, refetch } = useJobs();
  const deleteJobMutation = useDeleteJob();
  const clearAllMutation = useClearAllJobs();
  const renderFullMutation = useRenderFullDocumentary();
  const cancelJobMutation = useCancelJob();
  const retryJobMutation = useRetryJob();

  const laneBuckets = useMemo(() => {
    const active = jobs.filter(
      (j: any) =>
        STAGE_LANES[0].stages.includes(j.current_stage) &&
        j.status !== 'FAILED' &&
        j.status !== 'COMPLETED'
    );
    const qc1 = jobs.filter(
      (j: any) => j.current_stage === 'QC1' || j.status === 'AWAITING_APPROVAL'
    );
    const completed = jobs.filter(
      (j: any) =>
        STAGE_LANES[2].stages.includes(j.current_stage) ||
        j.status === 'COMPLETED' ||
        j.status === 'PUBLISHED'
    );
    const failed = jobs.filter((j: any) => j.status === 'FAILED');
    return { active, qc1, completed, failed };
  }, [jobs]);

  const filteredJobs = useMemo(() => {
    return jobs.filter((j: any) => {
      const q = searchQuery.trim().toLowerCase();
      if (
        q &&
        !String(j.niche || '').toLowerCase().includes(q) &&
        !String(j.id).includes(q) &&
        !String(j.current_stage || '').toLowerCase().includes(q)
      ) {
        return false;
      }
      if (stageFilter === 'active') return laneBuckets.active.some((x: any) => x.id === j.id);
      if (stageFilter === 'qc1') return laneBuckets.qc1.some((x: any) => x.id === j.id);
      if (stageFilter === 'completed') return laneBuckets.completed.some((x: any) => x.id === j.id);
      if (stageFilter === 'failed') return j.status === 'FAILED';
      return true;
    });
  }, [jobs, searchQuery, stageFilter, laneBuckets]);

  const inspectedJob = useMemo(() => {
    if (selectedJobId !== null) {
      const found = jobs.find((j: any) => j.id === selectedJobId);
      if (found) return found;
    }
    return laneBuckets.active[0] || laneBuckets.failed[0] || laneBuckets.qc1[0] || laneBuckets.completed[0] || jobs[0] || null;
  }, [jobs, selectedJobId, laneBuckets]);

  const inspectedVideoUrl = inspectedJob ? resolveVideoUrl(inspectedJob) : null;
  const inspectedError = inspectedJob?.config?.last_error || null;
  const inspectedIsFailed = inspectedJob?.status === 'FAILED';
  const inspectedIsActive = inspectedJob ? isJobActive(inspectedJob) : false;

  return (
    <div className="min-h-full flex flex-col pb-10 space-y-5">
      <div className="flex justify-between items-center flex-wrap gap-3 shrink-0">
        <div>
          <h1 className="text-base font-medium text-[var(--tx)]">Render queue</h1>
          <p className="text-[var(--mu)] text-[13px] mt-0.5">
            Track active workers, retry failed renders from saved checkpoints, and open cuts in QC1
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button type="button" variant="secondary" onClick={() => refetch()} title="Refresh queue">
            <RefreshCw size={13} />
            <span>Refresh</span>
          </Button>

          {jobs.length > 0 && (
            <Button
              type="button"
              variant="secondary"
              onClick={() => setIsConfirmClearOpen(true)}
              disabled={clearAllMutation.isPending}
              className="hover:!text-[var(--er)]"
            >
              <Trash2 size={14} />
              <span>Clear queue</span>
            </Button>
          )}

          <Button type="button" variant="primary" onClick={() => navigate('/create')}>
            <Plus size={14} />
            <span>New video</span>
          </Button>
        </div>
      </div>

      <div className="glass-panel p-3 grid grid-cols-2 lg:grid-cols-4 gap-3">
        {[
          {
            id: 'all',
            label: 'All jobs',
            count: jobs.length,
            sub: laneBuckets.failed.length > 0 ? `${laneBuckets.failed.length} failed` : 'Full queue',
            tally: laneBuckets.failed.length > 0 ? ('warn' as const) : undefined
          },
          {
            id: 'active',
            label: 'Active workers',
            count: laneBuckets.active.length,
            sub: 'Script, TTS, and FFmpeg',
            tally: laneBuckets.active.length > 0 ? ('live' as const) : undefined
          },
          {
            id: 'qc1',
            label: 'Awaiting QC1',
            count: laneBuckets.qc1.length,
            sub: 'Ready for storyboard review',
            tally: laneBuckets.qc1.length > 0 ? ('warn' as const) : undefined
          },
          {
            id: 'failed',
            label: 'Needs attention',
            count: laneBuckets.failed.length,
            sub: 'Failed or cancelled',
            tally: laneBuckets.failed.length > 0 ? ('warn' as const) : ('ok' as const)
          }
        ].map((node) => {
          const isSelected = stageFilter === node.id;
          return (
            <button
              key={node.id}
              type="button"
              onClick={() => setStageFilter(isSelected && node.id !== 'all' ? 'all' : node.id)}
              className={`glass-subcard p-3.5 text-left transition-colors cursor-pointer ${
                isSelected ? '!border-[var(--ac)] bg-[var(--ac-soft)]' : ''
              }`}
            >
              <div className="flex items-center gap-2">
                {node.tally && (
                  <span className="tally" data-state={node.tally} aria-hidden="true" />
                )}
                <span className="text-[12px] text-[var(--mu)] truncate">{node.label}</span>
              </div>
              <div className="text-2xl font-medium timecode text-[var(--tx)] mt-1">{node.count}</div>
              <div className="text-[12px] text-[var(--mu)] truncate mt-0.5">{node.sub}</div>
            </button>
          );
        })}
      </div>

      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="-mb-4">
          <Tabs
            tabs={['Stage board', 'Job table']}
            activeTab={activeTab}
            onChange={setActiveTab}
            ariaLabel="Pipeline view modes"
            counts={{
              'Stage board': filteredJobs.length,
              'Job table': filteredJobs.length
            }}
          />
        </div>

        <search aria-label="Search pipeline jobs" className="flex items-center gap-2">
          <div className="flex items-center gap-2 px-3 h-8 rounded-md bg-[var(--input-bg)] border border-[var(--input-border)] focus-within:border-[var(--ac)] transition-colors text-[13px]">
            <Search size={14} className="text-[var(--faint)] shrink-0" />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search topic, #id, or stage"
              className="w-48 bg-transparent outline-none text-[var(--tx)] placeholder:text-[var(--faint)]"
            />
            {(searchQuery || stageFilter !== 'all') && (
              <button
                type="button"
                onClick={() => {
                  setSearchQuery('');
                  setStageFilter('all');
                }}
                aria-label="Clear pipeline filter"
                title="Clear pipeline filter"
                className="grid place-items-center w-7 h-7 -mr-1.5 rounded text-[var(--mu)] hover:text-[var(--tx)] transition-colors cursor-pointer"
              >
                <X size={13} />
              </button>
            )}
          </div>
        </search>
      </div>

      {isError && (
        <div role="alert" className="p-3.5 bg-red-500/10 border border-red-500/35 text-[var(--er)] text-[13px] rounded-md">
          Unable to reach backend API. Verify the FastAPI server is running.
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        <div className="xl:col-span-8 min-w-0">
          <div role="tabpanel" aria-label="Stage board" hidden={activeTab !== 'Stage board'}>
            {activeTab === 'Stage board' && (
              <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                {STAGE_LANES.map((lane) => {
                  const laneJobs = filteredJobs.filter((j: any) => {
                    if (lane.id === 'active') {
                      return (
                        (lane.stages.includes(j.current_stage) || j.status === 'FAILED') &&
                        j.status !== 'COMPLETED' &&
                        j.status !== 'PUBLISHED' &&
                        j.current_stage !== 'QC1'
                      );
                    }
                    if (lane.id === 'qc1') {
                      return j.current_stage === 'QC1' || j.status === 'AWAITING_APPROVAL';
                    }
                    return (
                      lane.stages.includes(j.current_stage) ||
                      j.status === 'COMPLETED' ||
                      j.status === 'PUBLISHED'
                    );
                  });

                  return (
                    <div key={lane.id} className="glass-panel p-3.5 flex flex-col gap-3 min-w-0">
                      <div className="flex items-start justify-between gap-2 pb-2.5 border-b border-[var(--ln)]">
                        <div className="min-w-0">
                          <h2 className="text-[14px] font-medium text-[var(--tx)] truncate">
                            {lane.title}
                          </h2>
                          <p className="text-[12px] text-[var(--mu)] truncate">{lane.subtitle}</p>
                        </div>
                        <span className="timecode text-[12px] px-2 py-0.5 rounded bg-[var(--gl2)] text-[var(--mu)] shrink-0">
                          {laneJobs.length}
                        </span>
                      </div>

                      <div className="scroll-panel-stable flex flex-col gap-2.5 max-h-[600px] pr-0.5">
                        {laneJobs.length === 0 ? (
                          <div className="py-6 px-4 rounded-md bg-[var(--gl2)] text-center text-[12px] text-[var(--mu)]">
                            No jobs in {lane.title.toLowerCase()}
                          </div>
                        ) : (
                          laneJobs.map((job: any) => {
                            const isSelected = inspectedJob?.id === job.id;
                            const hasVideo = Boolean(resolveVideoUrl(job));
                            const progressVal = getJobProgress(job);
                            const thumbSrc = `/output/thumb_${job.id}_v1_16x9.jpg`;
                            const vidMeta = job.assets?.find((a: any) => a.type === 'VIDEO' || a.type === 'video')?.metadata;
                            const styleInfo = resolveStyleMeta(vidMeta?.unified_style || job.config?.unified_style || job.config?.genre);
                            const isSample = Boolean(vidMeta?.is_preview_sample || job.config?.preview_sample);
                            const isFailed = job.status === 'FAILED';
                            const isActive = isJobActive(job);
                            const lastErr = job.config?.last_error;

                            return (
                              <div
                                key={job.id}
                                onClick={() => setSelectedJobId(job.id)}
                                className={`glass-subcard overflow-hidden cursor-pointer transition-colors group ${
                                  isSelected ? '!border-[var(--ac)]' : ''
                                }`}
                              >
                                <div className="relative h-24 iridescent-card-crime overflow-hidden flex items-center justify-center">
                                  <img
                                    src={thumbSrc}
                                    alt=""
                                    className="w-full h-full object-cover"
                                    onError={(e) => {
                                      (e.currentTarget as HTMLImageElement).style.display = 'none';
                                    }}
                                  />
                                  <span className="preserve-white absolute top-2 left-2 px-1.5 py-0.5 rounded bg-black/65 text-[11px] font-mono text-white border border-white/15">
                                    <Meta
                                      className="!gap-x-1.5"
                                      items={[`#${job.id}`, job.config?.format || '9:16']}
                                    />
                                  </span>
                                  <span className="preserve-white absolute top-2 right-2 px-1.5 py-0.5 rounded bg-black/65 text-[11px] font-mono text-white">
                                    {isSample ? (
                                      <Meta className="!gap-x-1.5" items={['20s', styleInfo.code]} />
                                    ) : (
                                      styleInfo.shortLabel
                                    )}
                                  </span>
                                </div>

                                <div className="p-3 space-y-2">
                                  <div className="text-[13px] font-medium text-[var(--tx)] line-clamp-2 leading-snug">
                                    {job.niche}
                                  </div>

                                  <div className="flex items-center justify-between text-[12px] text-[var(--mu)] font-mono">
                                    <span>{formatVoiceShort(job.config?.voice)}</span>
                                    <span className={isFailed ? 'text-[var(--er)]' : ''}>
                                      {isFailed
                                        ? formatStageLabel(job.current_stage, 'Failed')
                                        : formatStageLabel(job.current_stage || job.status)}
                                    </span>
                                  </div>

                                  {isFailed && lastErr && (
                                    <div className="text-[11px] text-[var(--er)] line-clamp-2 leading-snug bg-red-500/10 px-2 py-1 rounded">
                                      {lastErr}
                                    </div>
                                  )}

                                  <Progress
                                    value={progressVal}
                                    color={isFailed ? 'var(--er)' : lane.accent}
                                    label={`Job ${job.id} render completion`}
                                  />

                                  <div className="flex items-center justify-between gap-1.5 pt-1">
                                    <div className="flex items-center gap-2">
                                      {isFailed ? (
                                        <button
                                          type="button"
                                          disabled={retryJobMutation.isPending}
                                          onClick={(e) => {
                                            e.stopPropagation();
                                            retryJobMutation.mutate(job.id);
                                          }}
                                          className="text-[12px] font-medium text-[var(--ac)] hover:underline inline-flex items-center gap-1 cursor-pointer"
                                        >
                                          <RotateCcw size={12} />
                                          <span>Retry</span>
                                        </button>
                                      ) : isActive ? (
                                        <button
                                          type="button"
                                          disabled={cancelJobMutation.isPending}
                                          onClick={(e) => {
                                            e.stopPropagation();
                                            cancelJobMutation.mutate(job.id);
                                          }}
                                          className="text-[12px] font-medium text-[var(--mu)] hover:text-[var(--er)] inline-flex items-center gap-1 cursor-pointer"
                                        >
                                          <Square size={11} />
                                          <span>Cancel</span>
                                        </button>
                                      ) : (
                                        <button
                                          type="button"
                                          onClick={(e) => {
                                            e.stopPropagation();
                                            navigate(`/qc1/${job.id}`);
                                          }}
                                          className="text-[12px] font-medium text-[var(--ac)] hover:underline inline-flex items-center gap-1 cursor-pointer"
                                        >
                                          <span>Open QC1</span>
                                        </button>
                                      )}
                                    </div>

                                    <div className="flex items-center gap-0.5">
                                      {hasVideo && (
                                        <a
                                          href={`/api/jobs/${job.id}/export`}
                                          onClick={(e) => e.stopPropagation()}
                                          aria-label={`Download ZIP package for job #${job.id}`}
                                          title="Download export ZIP package"
                                          className="grid place-items-center w-7 h-7 rounded-md text-[var(--mu)] hover:text-[var(--tx)] hover:bg-[var(--row-hover)] transition-colors"
                                        >
                                          <Download size={13} />
                                        </a>
                                      )}
                                      <button
                                        type="button"
                                        onClick={(e) => {
                                          e.stopPropagation();
                                          setJobPendingDelete(job);
                                        }}
                                        aria-label={`Delete job #${job.id}`}
                                        title="Delete job"
                                        className="grid place-items-center w-7 h-7 rounded-md text-[var(--mu)] hover:text-[var(--er)] hover:bg-[var(--row-hover)] transition-colors cursor-pointer"
                                      >
                                        <Trash2 size={13} />
                                      </button>
                                    </div>
                                  </div>
                                </div>
                              </div>
                            );
                          })
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div role="tabpanel" aria-label="Job table" hidden={activeTab !== 'Job table'}>
            {activeTab === 'Job table' && (
              <div
                role="region"
                aria-label="Pipeline execution history table"
                tabIndex={0}
                className="studio-table-region glass-panel !p-0 max-h-[620px]"
              >
                <table className="w-full text-[13px] border-collapse">
                  <thead className="bg-[var(--table-head)]">
                    <tr>
                      <th scope="col" className="p-3.5 text-left text-[var(--mu)] font-medium text-[12px] border-b border-[var(--ln)]">
                        Subject
                      </th>
                      <th scope="col" className="p-3.5 text-left text-[var(--mu)] font-medium text-[12px] border-b border-[var(--ln)]">
                        Stage
                      </th>
                      <th scope="col" className="p-3.5 text-left text-[var(--mu)] font-medium text-[12px] border-b border-[var(--ln)]">
                        Spec
                      </th>
                      <th scope="col" className="p-3.5 text-right text-[var(--mu)] font-medium text-[12px] border-b border-[var(--ln)]">
                        Actions
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredJobs.map((job: any) => {
                      const isFailed = job.status === 'FAILED';
                      const isActive = isJobActive(job);
                      const isDone =
                        job.status === 'COMPLETED' ||
                        job.status === 'PUBLISHED' ||
                        job.current_stage === 'READY_TO_PUBLISH';
                      const isQC = job.current_stage === 'QC1';
                      const hasVideo = Boolean(resolveVideoUrl(job));
                      const isSelected = inspectedJob?.id === job.id;

                      return (
                        <tr
                          key={job.id}
                          onClick={() => setSelectedJobId(job.id)}
                          className={`border-b border-[var(--ln-subtle)] cursor-pointer transition-colors ${
                            isSelected ? 'bg-[var(--ac-soft)]' : 'hover:bg-[var(--row-hover)]'
                          }`}
                        >
                          <td className="p-3.5">
                            <div className="font-medium text-[var(--tx)] line-clamp-1">{job.niche}</div>
                            <div className="text-[12px] font-mono text-[var(--mu)]">
                              <Meta items={[`#${job.id}`, formatVoiceShort(job.config?.voice)]} />
                            </div>
                          </td>
                          <td className="p-3.5 whitespace-nowrap">
                            {isFailed ? (
                              <Badge variant="danger">{formatStageLabel(job.current_stage, 'Failed')}</Badge>
                            ) : isDone ? (
                              <Badge variant="success">
                                {formatStageLabel(job.current_stage, 'Completed')}
                              </Badge>
                            ) : isQC ? (
                              <Badge variant="warning">QC1 review</Badge>
                            ) : (
                              <Badge variant="info">
                                {formatStageLabel(job.current_stage, 'Running')}
                              </Badge>
                            )}
                          </td>
                          <td className="p-3.5 text-[12px] text-[var(--mu)] font-mono whitespace-nowrap">
                            <Meta
                              items={[
                                job.config?.format || '9:16',
                                resolveStyleMeta(job.config?.unified_style || job.config?.genre).shortLabel
                              ]}
                            />
                          </td>
                          <td className="p-3.5 whitespace-nowrap">
                            <div className="flex items-center justify-end gap-1">
                              {isFailed && (
                                <button
                                  type="button"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    retryJobMutation.mutate(job.id);
                                  }}
                                  className="inline-flex items-center gap-1 px-2.5 h-7 rounded-md bg-[var(--gl2)] border border-[var(--input-border)] text-[var(--tx)] hover:border-[var(--ac)] text-[12px] font-medium transition-colors cursor-pointer"
                                  title="Retry from saved stage checkpoint"
                                >
                                  <RotateCcw size={12} className="text-[var(--ac)]" />
                                  <span>Retry</span>
                                </button>
                              )}
                              {isActive && (
                                <button
                                  type="button"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    cancelJobMutation.mutate(job.id);
                                  }}
                                  className="inline-flex items-center gap-1 px-2.5 h-7 rounded-md bg-[var(--gl2)] border border-[var(--input-border)] text-[var(--mu)] hover:text-[var(--er)] text-[12px] font-medium transition-colors cursor-pointer"
                                  title="Cancel running job"
                                >
                                  <Square size={11} />
                                  <span>Cancel</span>
                                </button>
                              )}
                              {hasVideo && (
                                <a
                                  href={`/api/jobs/${job.id}/export`}
                                  onClick={(e) => e.stopPropagation()}
                                  className="inline-flex items-center gap-1 px-2.5 h-7 rounded-md bg-[var(--gl2)] border border-[var(--input-border)] text-[var(--tx)] hover:border-[var(--ac)] text-[12px] font-medium transition-colors"
                                  title="Download export ZIP package"
                                >
                                  <Download size={12} className="text-[var(--mu)]" />
                                  <span>ZIP</span>
                                </a>
                              )}
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  navigate(`/qc1/${job.id}`);
                                }}
                                aria-label={`Open job #${job.id} in QC1`}
                                title="Open in QC1"
                                className="grid place-items-center w-7 h-7 rounded-md text-[var(--mu)] hover:text-[var(--tx)] hover:bg-[var(--gl2)] transition-colors cursor-pointer"
                              >
                                <ExternalLink size={14} />
                              </button>
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setJobPendingDelete(job);
                                }}
                                aria-label={`Delete job #${job.id}`}
                                title="Delete job"
                                className="grid place-items-center w-7 h-7 rounded-md text-[var(--mu)] hover:text-[var(--er)] hover:bg-[var(--gl2)] transition-colors cursor-pointer"
                              >
                                <Trash2 size={14} />
                              </button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                    {filteredJobs.length === 0 && !isLoading && (
                      <tr>
                        <td colSpan={4} className="p-8 text-center text-[var(--mu)] text-[13px]">
                          No matching jobs found.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>

        {/* Sticky Preview Monitor & Checkpoint Actions */}
        <div className="xl:col-span-4 flex flex-col gap-5 xl:sticky xl:top-4 min-w-0">
          <div className="glass-panel p-4 space-y-3.5">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span
                  className="tally"
                  data-state={
                    inspectedIsFailed
                      ? 'warn'
                      : inspectedVideoUrl
                      ? 'ok'
                      : inspectedJob
                      ? 'live'
                      : undefined
                  }
                  aria-hidden="true"
                />
                <span className="text-[13px] font-medium text-[var(--tx)]">
                  Preview monitor
                </span>
              </div>
              {inspectedJob && (
                <span className="font-mono text-[12px] text-[var(--mu)]">
                  #{inspectedJob.id}
                </span>
              )}
            </div>

            {inspectedJob ? (
              <>
                <div className="rounded-md overflow-hidden border border-[var(--ln)] bg-black flex items-center justify-center min-h-[210px] max-h-[300px]">
                  {inspectedVideoUrl ? (
                    <video
                      key={inspectedVideoUrl}
                      src={inspectedVideoUrl}
                      poster={`/output/thumb_${inspectedJob.id}_v1_16x9.jpg`}
                      controls
                      playsInline
                      className="w-full max-h-[296px] object-contain"
                    />
                  ) : (
                    <div className="p-6 text-center space-y-2">
                      {inspectedIsFailed ? (
                        <AlertCircle size={18} className="text-[var(--er)] mx-auto" />
                      ) : (
                        <Cpu size={18} className="text-[#9a9b9f] mx-auto" />
                      )}
                      <div className="text-[13px] font-medium text-[#ececea]">
                        {inspectedIsFailed
                          ? 'Render stopped'
                          : `Stage: ${formatStageLabel(inspectedJob.current_stage || inspectedJob.status)}`}
                      </div>
                      <div className="text-[12px] text-[#9a9b9f] max-w-xs mx-auto">
                        {inspectedError || 'Video preview appears once final assembly completes.'}
                      </div>
                    </div>
                  )}
                </div>

                <div>
                  <h3 className="text-[14px] font-medium text-[var(--tx)] leading-snug line-clamp-2">
                    {inspectedJob.niche}
                  </h3>
                  <div className="mt-1.5 text-[12px] font-mono text-[var(--mu)]">
                    <Meta
                      items={[
                        inspectedJob.config?.format || '9:16',
                        resolveStyleMeta(inspectedJob.config?.unified_style || inspectedJob.config?.genre).shortLabel,
                        formatVoiceShort(inspectedJob.config?.voice),
                        formatStageLabel(inspectedJob.current_stage || inspectedJob.status)
                      ]}
                    />
                  </div>
                  {inspectedIsFailed && inspectedError && (
                    <div className="mt-2 p-2.5 rounded-md bg-red-500/10 border border-red-500/30 text-xs text-[var(--er)]">
                      {inspectedError}
                    </div>
                  )}
                  {Boolean(inspectedJob.config?.preview_sample) && !inspectedIsFailed && (
                    <Button
                      type="button"
                      variant="primary"
                      disabled={renderFullMutation.isPending}
                      onClick={() => renderFullMutation.mutate(inspectedJob.id)}
                      className="mt-2.5 w-full"
                    >
                      {renderFullMutation.isPending
                        ? 'Starting full render...'
                        : `Approve 20s sample, render full (${inspectedJob.config?.full_target_duration || inspectedJob.config?.duration || '60s'})`}
                    </Button>
                  )}
                </div>

                <div className="grid grid-cols-2 gap-2 pt-1">
                  {inspectedIsFailed ? (
                    <Button
                      type="button"
                      variant="primary"
                      disabled={retryJobMutation.isPending}
                      onClick={() => retryJobMutation.mutate(inspectedJob.id)}
                    >
                      <RotateCcw size={13} />
                      <span>{retryJobMutation.isPending ? 'Resuming...' : 'Retry checkpoint'}</span>
                    </Button>
                  ) : inspectedIsActive ? (
                    <Button
                      type="button"
                      variant="danger"
                      disabled={cancelJobMutation.isPending}
                      onClick={() => cancelJobMutation.mutate(inspectedJob.id)}
                    >
                      <Square size={12} />
                      <span>{cancelJobMutation.isPending ? 'Stopping...' : 'Cancel job'}</span>
                    </Button>
                  ) : (
                    <Button
                      type="button"
                      variant="primary"
                      onClick={() => navigate(`/qc1/${inspectedJob.id}`)}
                    >
                      <ExternalLink size={13} />
                      <span>Open in QC1</span>
                    </Button>
                  )}

                  {inspectedVideoUrl ? (
                    <a
                      href={`/api/jobs/${inspectedJob.id}/export`}
                      className="h-8 px-3 rounded-md bg-[var(--gl2)] hover:bg-[var(--row-hover)] border border-[var(--input-border)] text-[var(--tx)] font-medium text-[13px] flex items-center justify-center gap-1.5 transition-colors"
                    >
                      <Package size={13} className="text-[var(--mu)]" />
                      <span>Export ZIP</span>
                    </a>
                  ) : (
                    <Button
                      type="button"
                      variant="secondary"
                      onClick={() => navigate('/create')}
                    >
                      <Plus size={13} />
                      <span>New video</span>
                    </Button>
                  )}
                </div>
              </>
            ) : (
              <div className="p-6 text-center text-[13px] text-[var(--mu)] space-y-3">
                <p>No renders in queue yet. Start a video to monitor stages and preview output here.</p>
                <Button type="button" onClick={() => navigate('/create')}>
                  <Plus size={14} />
                  <span>Go to Create</span>
                </Button>
              </div>
            )}
          </div>
        </div>
      </div>

      <ConfirmDialog
        isOpen={isConfirmClearOpen}
        title="Clear all pipeline jobs?"
        description="This removes all queued, active, and completed job entries from the pipeline."
        confirmLabel="Clear queue"
        onConfirm={() => {
          setIsConfirmClearOpen(false);
          clearAllMutation.mutate();
        }}
        onCancel={() => setIsConfirmClearOpen(false)}
      />

      <ConfirmDialog
        isOpen={Boolean(jobPendingDelete)}
        title={jobPendingDelete ? `Delete job #${jobPendingDelete.id}?` : 'Delete job?'}
        description={
          jobPendingDelete
            ? `Remove "${jobPendingDelete.niche}" from the pipeline?`
            : 'Remove this job from the pipeline?'
        }
        confirmLabel="Delete job"
        onConfirm={() => {
          if (jobPendingDelete) {
            deleteJobMutation.mutate(jobPendingDelete.id);
          }
          setJobPendingDelete(null);
        }}
        onCancel={() => setJobPendingDelete(null)}
      />
    </div>
  );
}
