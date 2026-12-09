import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { useJobs, useDeleteJob, useFailsafeStatus } from '../api/client';
import { hasPlayableVideo } from '../lib/jobs';
import { Button, ConfirmDialog, Meta } from '../components/ui';
import { resolveStyleMeta } from '../lib/directorStyles';
import { Trash2, X, ArrowRight, Play } from 'lucide-react';

interface DashboardProps {
  globalSearch?: string;
}

const RECENT_ROWS = 8;

const FILTER_PILLS = [
  { id: 'all', label: 'All' },
  { id: 'review', label: 'Needs review' },
  { id: 'failed', label: 'Failed' }
];

export function formatJobStage(stage?: string, status?: string): string {
  if (String(status || '').toUpperCase() === 'FAILED') return 'Failed';
  const raw = String(stage || status || 'QUEUED').toUpperCase();
  if (raw === 'QC1') return 'Needs review';
  if (raw === 'READY_TO_PUBLISH') return 'Ready to publish';
  if (raw === 'PUBLISHED') return 'Published';
  if (raw === 'COMPLETED') return 'Completed';
  if (raw === 'SCRIPT' || raw === 'RESEARCH' || raw === 'IDEA') return 'Writing script';
  if (raw === 'AUDIO') return 'Recording voice';
  if (raw === 'PLATES') return 'Rendering scenes';
  if (raw === 'VIDEO' || raw === 'FFMPEG') return 'Encoding video';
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

const isReviewJob = (j: any) => j.current_stage === 'QC1' || j.status === 'AWAITING_APPROVAL';
const isFailedJob = (j: any) => j.status === 'FAILED';

function Thumb({ jobId, className }: { jobId: number; className: string }) {
  const [missing, setMissing] = useState(false);
  return (
    <div className={`relative rounded iridescent-card-crime overflow-hidden shrink-0 flex items-center justify-center ${className}`}>
      {!missing && (
        <img
          src={`/output/thumb_${jobId}_v1_16x9.jpg`}
          alt=""
          className="w-full h-full object-cover"
          onError={() => setMissing(true)}
        />
      )}
    </div>
  );
}

export default function Dashboard({ globalSearch = '' }: DashboardProps) {
  const navigate = useNavigate();
  const { data: jobs = [], isLoading: isJobsLoading } = useJobs();
  const { data: failsafeStatus } = useFailsafeStatus();
  const deleteJobMutation = useDeleteJob();

  const [activeFilter, setActiveFilter] = useState<string>('all');
  const [localSearch, setLocalSearch] = useState<string>('');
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
      !['QC1', 'READY_TO_PUBLISH', 'PUBLISHED', 'COMPLETED'].includes(j.current_stage)
  );
  const reviewJobs = jobs.filter(isReviewJob);
  const failedJobs = jobs.filter(isFailedJob);
  // Counts only videos whose file is still on disk (the output folder also holds thumbnails and samples).
  const videoJobs = jobs.filter((j: any) => hasPlayableVideo(j));
  const renderedMinutes = (videoJobs.reduce((acc: number, j: any) => acc + parseSecondsEstimate(j), 0) / 60).toFixed(1);

  const filteredJobs = jobs.filter((j: any) => {
    const q = localSearch.trim().toLowerCase();
    const matchesSearch =
      !q ||
      (j.niche || '').toLowerCase().includes(q) ||
      String(j.id).includes(q) ||
      formatJobStage(j.current_stage, j.status).toLowerCase().includes(q);
    if (!matchesSearch) return false;
    if (activeFilter === 'review') return isReviewJob(j);
    if (activeFilter === 'failed') return isFailedJob(j);
    return true;
  });

  const spotlightJob = reviewJobs[0] || null;

  return (
    <div className="flex flex-col gap-5 pb-6">
      <div>
        <h1 className="text-base font-medium text-[var(--tx)]">Overview</h1>
        <p className="text-[13px] text-[var(--mu)] mt-0.5">Your videos and what needs your attention</p>
      </div>

      {failsafeStatus?.sqlite_wal_full_sync === false && (
        <div role="alert" className="glass-panel px-4 py-2.5 text-[13px] text-[var(--wa)] flex items-center justify-between gap-3">
          <span className="flex items-center gap-2">
            <span className="tally" data-state="warn" aria-hidden="true" />
            <span>The database safety check needs attention. Review storage settings before long renders.</span>
          </span>
          <Button type="button" variant="secondary" onClick={() => navigate('/settings')}>
            Open Settings
          </Button>
        </div>
      )}

      {spotlightJob && (
        <div className="glass-panel p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-[var(--ac)]">
          <div className="flex items-center gap-3.5 min-w-0">
            <div className="relative">
              <Thumb jobId={spotlightJob.id} className="w-16 h-11" />
              <Play size={12} className="text-white absolute inset-0 m-auto" />
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2 text-xs text-[var(--mu)]">
                <span className="tally" data-state="warn" aria-hidden="true" />
                <span>
                  {reviewJobs.length === 1 ? '1 video needs your review' : `${reviewJobs.length} videos need your review`}
                </span>
              </div>
              <div className="text-[14px] font-medium text-[var(--tx)] truncate mt-0.5">{spotlightJob.niche}</div>
              <Meta
                className="text-[11px] text-[var(--mu)] mt-0.5"
                items={[
                  `#${spotlightJob.id}`,
                  spotlightJob.config?.format || '9:16',
                  resolveStyleMeta(spotlightJob.config?.unified_style || spotlightJob.config?.genre).shortLabel
                ]}
              />
            </div>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {reviewJobs.length > 1 && (
              <Button type="button" variant="secondary" onClick={() => navigate('/pipeline')}>
                See all {reviewJobs.length}
              </Button>
            )}
            <Button type="button" variant="primary" onClick={() => navigate(`/review/${spotlightJob.id}`)}>
              <span>Review</span>
              <ArrowRight size={14} />
            </Button>
          </div>
        </div>
      )}

      <div className="glass-panel p-5 grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="flex flex-col min-w-0">
          <span className="text-[12px] text-[var(--mu)]">Needs review</span>
          <span className="timecode text-2xl font-medium text-[var(--tx)] mt-1">{reviewJobs.length}</span>
        </div>
        <div className="flex flex-col min-w-0 md:border-l md:pl-6 border-[var(--ln)]">
          <span className="text-[12px] text-[var(--mu)]">Rendering now</span>
          <span className="timecode text-2xl font-medium text-[var(--tx)] mt-1">{activeJobs.length}</span>
          {failedJobs.length > 0 && (
            <span className="text-[12px] text-[var(--wa)] mt-1">{failedJobs.length} failed</span>
          )}
        </div>
        <div className="flex flex-col min-w-0 md:border-l md:pl-6 border-[var(--ln)]">
          <span className="text-[12px] text-[var(--mu)]">Videos made</span>
          <div className="flex items-baseline gap-2 mt-1">
            <span className="timecode text-2xl font-medium text-[var(--tx)]">
              {videoJobs.length}
            </span>
            <span className="text-[13px] text-[var(--mu)]">{renderedMinutes} min in total</span>
          </div>
        </div>
      </div>

      <div className="glass-panel p-5 flex flex-col gap-3">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <div className="flex items-center gap-2 flex-wrap">
            <h2 className="text-[15px] font-medium text-[var(--tx)]">Recent videos</h2>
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
          <div className="flex items-center gap-1">
            {FILTER_PILLS.map((pill) => {
              const isSelected = activeFilter === pill.id;
              return (
                <button
                  key={pill.id}
                  type="button"
                  aria-pressed={isSelected}
                  onClick={() => setActiveFilter(pill.id)}
                  className={`px-2 h-6 rounded text-[11px] font-medium transition-colors cursor-pointer ${
                    isSelected ? 'bg-[var(--ac)] text-white' : 'bg-[var(--gl2)] text-[var(--mu)] hover:text-[var(--tx)]'
                  }`}
                >
                  {pill.label}
                </button>
              );
            })}
          </div>
        </div>

        <div role="region" aria-label="Recent videos" tabIndex={0} className="studio-table-region">
          <table className="w-full text-left border-collapse">
            <thead className="bg-[var(--table-head)]">
              <tr className="border-b border-[var(--ln)] text-[12px] font-medium text-[var(--mu)]">
                <th scope="col" className="py-2 pr-3 font-medium">Topic</th>
                <th scope="col" className="py-2 px-3 font-medium">Status</th>
                <th scope="col" className="py-2 px-3 font-medium">Style &amp; ratio</th>
                <th scope="col" className="py-2 pl-3 text-right font-medium">Created</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--ln)] text-[13px]">
              {filteredJobs.slice(0, RECENT_ROWS).map((job: any) => {
                const isFailed = isFailedJob(job);
                const isReady =
                  isReviewJob(job) ||
                  job.current_stage === 'READY_TO_PUBLISH' ||
                  job.status === 'COMPLETED' ||
                  job.status === 'PUBLISHED';
                const createdDate = job.created_at ? new Date(job.created_at) : null;
                const timeStr = createdDate
                  ? createdDate.toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
                  : '';
                const sMeta = resolveStyleMeta(job.config?.unified_style || job.config?.genre);
                return (
                  <tr
                    key={job.id}
                    onClick={() => navigate(isFailed ? '/pipeline' : `/review/${job.id}`)}
                    className="cursor-pointer transition-colors hover:bg-[var(--row-hover)]"
                  >
                    <td className="py-2.5 pr-3 font-normal text-[var(--tx)] flex items-center gap-2.5">
                      <Thumb jobId={job.id} className="w-9 h-6" />
                      <span className="truncate max-w-[320px]">{job.niche}</span>
                    </td>
                    <td className="py-2.5 px-3">
                      <span className="inline-flex items-center gap-2 text-[12px] text-[var(--tx)]">
                        <span className="tally" data-state={isFailed ? 'warn' : isReady ? 'ok' : 'live'} aria-hidden="true" />
                        <span>{formatJobStage(job.current_stage, job.status)}</span>
                      </span>
                    </td>
                    <td className="py-2.5 px-3">
                      <Meta items={[sMeta.shortLabel, job.config?.format || '9:16']} className="text-[12px] text-[var(--mu)]" />
                    </td>
                    <td className="py-2.5 pl-3 text-right text-[12px]">
                      <div className="flex items-center justify-end gap-1">
                        <span className="text-[var(--mu)] mr-1">{timeStr}</span>
                        <button
                          type="button"
                          aria-label={`Delete video ${job.id}`}
                          onClick={(e) => {
                            e.stopPropagation();
                            setJobPendingDelete(job);
                          }}
                          className="w-7 h-7 grid place-items-center rounded hover:bg-red-500/10 text-[var(--mu)] hover:text-[var(--er)] transition-colors cursor-pointer"
                          title="Delete video"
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
                    {isJobsLoading ? 'Loading videos...' : jobs.length === 0 ? 'No videos yet. Use New video to make your first one.' : 'No videos match this filter'}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        {filteredJobs.length > RECENT_ROWS && (
          <button
            type="button"
            onClick={() => navigate('/pipeline')}
            className="self-start text-xs font-medium text-[var(--ac)] hover:underline cursor-pointer"
          >
            See all {filteredJobs.length} in Pipeline
          </button>
        )}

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
            if (jobPendingDelete) deleteJobMutation.mutate(jobPendingDelete.id);
            setJobPendingDelete(null);
          }}
          onCancel={() => setJobPendingDelete(null)}
        />
      </div>
    </div>
  );
}
