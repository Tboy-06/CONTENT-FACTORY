import { useState, useMemo, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Download,
  Trash2,
  Plus,
  Search,
  Package,
  ArrowRight,
  Play,
  ExternalLink,
  X,
  Copy,
  Check,
  FileText
} from 'lucide-react';
import {
  useJobs,
  useDeleteJob,
  useHouseQuotas,
  useContinueHarvesterMilestone,
  useLearnedRules,
  useTeachDirectorRule,
  useDeleteLearnedRule,
  useUpdateLearnedPreferences
} from '../api/client';
import {
  Button,
  Badge,
  EmptyState,
  Tabs,
  ConfirmDialog,
  Progress,
  ProgressRing,
  Meta
} from '../components/ui';
import { resolveStyleMeta } from '../lib/directorStyles';

const STATUS_FILTERS = [
  { id: 'All', label: 'All videos' },
  { id: 'READY', label: 'QC1 ready' },
  { id: 'COMPLETED', label: 'Completed' },
  { id: 'PUBLISHED', label: 'Published' }
];

const GRADE_OPTIONS = [
  { id: '', label: 'Auto (match style)' },
  { id: 'hard_bw', label: 'Hard B&W 35mm' },
  { id: 'teal_split', label: 'Teal split noir' },
  { id: 'amber', label: 'Archival amber' },
  { id: 'cinema_scope', label: 'Cinema scope' },
  { id: 'action_crush', label: 'Action crush' },
  { id: 'skit_warm', label: 'Studio warm' }
];

const VOICE_OPTIONS = [
  { id: '', label: 'Use project default' },
  { id: 'en-US-AndrewMultilingualNeural', label: 'Andrew Multilingual' },
  { id: 'en-US-AvaMultilingualNeural', label: 'Ava Multilingual' },
  { id: 'en-US-BrianMultilingualNeural', label: 'Brian Multilingual' },
  { id: 'am_michael', label: 'Kokoro-82M Michael (CPU)' }
];

const TEMPLATE_OPTIONS = [
  'red_slam_word',
  'stat_counter',
  'quote_box',
  '3_item_list',
  'workflow_stepper',
  'star_badge'
];

const PRESERVED_ACRONYMS = new Set([
  'QC',
  'QC1',
  'QC2',
  'MP4',
  'SRT',
  'RAG',
  'SHA-256',
  'LUFS',
  'GPU',
  'CPU',
  'API',
  'TTS',
  'SFX',
  'BGM',
  'SEO',
  'ZIP',
  'UI'
]);

function toSentenceLabel(raw?: string, fallback = 'Ready'): string {
  const cleaned = String(raw || '')
    .replace(/^HOUSE_\d+_/, '')
    .replace(/_/g, ' ')
    .trim();
  if (!cleaned) return fallback;
  return cleaned
    .split(/\s+/)
    .map((word, idx) => {
      const upper = word.toUpperCase();
      if (upper === 'FFMPEG') return 'FFmpeg';
      if (PRESERVED_ACRONYMS.has(upper)) return upper;
      const lower = word.toLowerCase();
      return idx === 0 ? lower.charAt(0).toUpperCase() + lower.slice(1) : lower;
    })
    .join(' ');
}

function resolveVaultVideoUrl(job: any): string | null {
  const videoAsset = job?.assets?.find((a: any) => a.type === 'VIDEO' || a.type === 'video');
  const videoMeta = videoAsset?.metadata || {};
  if (videoMeta.video_url) return videoMeta.video_url;
  if (videoAsset?.path) return `/output/${String(videoAsset.path).split(/[\\/]/).pop()}`;
  return null;
}

export default function Vault() {
  const navigate = useNavigate();
  const { data: jobs = [], isLoading } = useJobs();
  const { data: houseQuotas } = useHouseQuotas();
  const { data: learnedRulesData } = useLearnedRules();
  const deleteJobMutation = useDeleteJob();
  const continueMilestoneMutation = useContinueHarvesterMilestone();
  const teachRuleMutation = useTeachDirectorRule();
  const deleteRuleMutation = useDeleteLearnedRule();
  const updatePrefsMutation = useUpdateLearnedPreferences();

  const [newRuleInput, setNewRuleInput] = useState('');
  const [activeTab, setActiveTab] = useState('Media archive');
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [formatFilter, setFormatFilter] = useState<'ALL' | '9:16' | '16:9'>('ALL');
  const [ruleCategoryFilter, setRuleCategoryFilter] = useState('ALL');
  const [ruleSearch, setRuleSearch] = useState('');
  const [selectedVaultJobId, setSelectedVaultJobId] = useState<number | null>(null);
  const [copiedVaultField, setCopiedVaultField] = useState<string | null>(null);
  const [showDossier, setShowDossier] = useState(false);
  const [jobPendingDelete, setJobPendingDelete] = useState<any | null>(null);

  // Editable structured preferences from user_preferences.json
  const [prefMaxWords, setPrefMaxWords] = useState<string>('');
  const [prefMaxDur, setPrefMaxDur] = useState<string>('');
  const [prefGrade, setPrefGrade] = useState<string>('');
  const [prefVoice, setPrefVoice] = useState<string>('');
  const [prefBannedTemplates, setPrefBannedTemplates] = useState<string[]>([]);
  const [prefsSavedMsg, setPrefsSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    const p = learnedRulesData?.preferences;
    if (p) {
      setPrefMaxWords(p.max_headline_words ? String(p.max_headline_words) : '');
      setPrefMaxDur(p.max_beat_duration ? String(p.max_beat_duration) : '');
      setPrefGrade(p.preferred_grade || '');
      setPrefVoice(p.preferred_voice || '');
      setPrefBannedTemplates(Array.isArray(p.banned_templates) ? p.banned_templates : []);
    }
  }, [learnedRulesData?.preferences]);

  const vaultJobs = useMemo(
    () =>
      jobs.filter(
        (j: any) =>
          j.status === 'COMPLETED' ||
          j.status === 'PUBLISHED' ||
          j.current_stage === 'QC1' ||
          j.current_stage === 'READY_TO_PUBLISH' ||
          j.assets?.some((a: any) => a.type === 'VIDEO' || a.type === 'video')
      ),
    [jobs]
  );

  const filteredJobs = useMemo(
    () =>
      vaultJobs.filter((j: any) => {
        if (search && !String(j.niche || '').toLowerCase().includes(search.toLowerCase())) {
          return false;
        }
        const fmt = j.config?.format || '9:16';
        if (formatFilter !== 'ALL' && fmt !== formatFilter) return false;
        if (statusFilter === 'READY') {
          return (
            j.current_stage === 'QC1' ||
            j.current_stage === 'READY_TO_PUBLISH' ||
            j.status === 'AWAITING_APPROVAL'
          );
        }
        if (statusFilter !== 'All' && j.status !== statusFilter) return false;
        return true;
      }),
    [vaultJobs, search, statusFilter, formatFilter]
  );

  const screenedJob = useMemo(() => {
    if (selectedVaultJobId !== null) {
      const match = vaultJobs.find((j: any) => j.id === selectedVaultJobId);
      if (match) return match;
    }
    return filteredJobs[0] || vaultJobs[0] || null;
  }, [vaultJobs, filteredJobs, selectedVaultJobId]);

  const screenedVideoUrl = screenedJob ? resolveVaultVideoUrl(screenedJob) : null;
  const screenedVideoMeta =
    screenedJob?.assets?.find((a: any) => a.type === 'VIDEO' || a.type === 'video')?.metadata || {};
  const screenedDossier = screenedVideoMeta?.fact_dossier || null;

  const qData = houseQuotas?.data;
  const totalRecords = qData?.total_records ?? 0;
  const masterTarget = qData?.target_total ?? 0;
  const milestoneCap = qData?.current_milestone_cap ?? 0;
  const milestoneStatus = qData?.milestone_status ?? 'IDLE';
  const isHarvesterLive = Boolean(qData?.harvester_active);
  const isPausedForRender =
    Boolean(qData?.render_lock_active) || milestoneStatus === 'PAUSED_FOR_ACTIVE_RENDER';
  const isAtMilestone =
    milestoneStatus === 'PAUSED_AT_100K_CHECKPOINT' ||
    (milestoneCap > 0 && totalRecords >= milestoneCap);
  const lastHarvested = qData?.last_harvested_item;
  const houses = qData?.houses || {};

  const rules = learnedRulesData?.rules || [];
  const totalRules = learnedRulesData?.total_rules ?? rules.length;

  const ruleCategories = useMemo(() => {
    const cats = Array.from(new Set(rules.map((r) => r.category).filter(Boolean)));
    return ['ALL', ...cats];
  }, [rules]);

  const filteredRules = useMemo(
    () =>
      rules.filter((r) => {
        if (ruleCategoryFilter !== 'ALL' && r.category !== ruleCategoryFilter) return false;
        if (
          ruleSearch &&
          !r.lesson.toLowerCase().includes(ruleSearch.toLowerCase()) &&
          !String(r.context_topic || '').toLowerCase().includes(ruleSearch.toLowerCase())
        ) {
          return false;
        }
        return true;
      }),
    [rules, ruleCategoryFilter, ruleSearch]
  );

  const maxRuleHits = Math.max(...rules.map((r) => Number(r.occurrences || 1)), 5);

  const handleSavePrefs = async () => {
    await updatePrefsMutation.mutateAsync({
      max_headline_words: prefMaxWords ? Number(prefMaxWords) : null,
      max_beat_duration: prefMaxDur ? Number(prefMaxDur) : null,
      preferred_grade: prefGrade || null,
      preferred_voice: prefVoice || null,
      banned_templates: prefBannedTemplates
    });
    setPrefsSavedMsg('Preferences updated');
    setTimeout(() => setPrefsSavedMsg(null), 2500);
  };

  const toggleBannedTemplate = (tmpl: string) => {
    setPrefBannedTemplates((prev) =>
      prev.includes(tmpl) ? prev.filter((t) => t !== tmpl) : [...prev, tmpl]
    );
  };

  return (
    <div className="min-h-full flex flex-col pb-10 space-y-5">
      <div className="flex justify-between items-center flex-wrap gap-3 shrink-0">
        <div>
          <h1 className="text-base font-medium text-[var(--tx)]">
            Finished renders &amp; learned rules
          </h1>
          <p className="text-[var(--mu)] text-[13px] mt-0.5">
            Archive of rendered videos, editable editorial rules, and 5-house training progress
          </p>
        </div>

        <Button type="button" variant="primary" onClick={() => navigate('/create')}>
          <Plus size={14} />
          <span>New video</span>
        </Button>
      </div>

      <div className="glass-panel p-5 grid grid-cols-1 md:grid-cols-3 gap-5 md:divide-x divide-[var(--ln)]">
        <div className="md:pr-5">
          <span className="text-[12px] text-[var(--mu)]">Archived videos</span>
          <div className="text-2xl font-medium timecode text-[var(--tx)] mt-1">
            {vaultJobs.length}
          </div>
          <p className="text-[12px] text-[var(--mu)] mt-0.5">
            Finished renders with MP4 and ZIP exports
          </p>
        </div>

        <div className="md:px-5">
          <span className="text-[12px] text-[var(--mu)]">Learned rules</span>
          <div className="text-2xl font-medium timecode text-[var(--tx)] mt-1">
            {totalRules}
          </div>
          <p className="text-[12px] text-[var(--mu)] mt-0.5">
            Editorial rules applied to new scripts
          </p>
        </div>

        <div className="flex items-center justify-between gap-3 md:pl-5">
          <div className="min-w-0">
            <span className="text-[12px] text-[var(--mu)]">5-house dataset</span>
            <div className="text-2xl font-medium timecode text-[var(--tx)] mt-1 truncate">
              {qData ? totalRecords.toLocaleString() : '--'}
              <span className="text-[13px] font-normal text-[var(--mu)]">
                {' '}
                / {milestoneCap > 0 ? milestoneCap.toLocaleString() : '--'}
              </span>
            </div>
            <p className="text-[12px] text-[var(--mu)] mt-0.5 flex items-center gap-2">
              <span
                className="tally"
                data-state={
                  isAtMilestone || isPausedForRender
                    ? 'warn'
                    : isHarvesterLive
                    ? 'ok'
                    : undefined
                }
                aria-hidden="true"
              />
              <span>
                {isAtMilestone
                  ? 'Checkpoint reached'
                  : isPausedForRender
                  ? 'Paused for active render'
                  : isHarvesterLive
                  ? 'Harvester syncing'
                  : 'Harvester idle'}
              </span>
            </p>
          </div>
          <ProgressRing
            value={totalRecords}
            max={Math.max(1, milestoneCap)}
            size={52}
            color={isAtMilestone || isPausedForRender ? 'var(--wa)' : 'var(--ac)'}
            label="5-house current milestone completion"
          />
        </div>
      </div>

      <div className="-mb-2">
        <Tabs
          tabs={['Media archive', 'Learned rules', '5-house dataset']}
          activeTab={activeTab}
          onChange={setActiveTab}
          ariaLabel="Vault sections"
          counts={{
            'Media archive': vaultJobs.length,
            'Learned rules': totalRules,
            '5-house dataset': Object.keys(houses).length || 5
          }}
        />
      </div>

      <div role="tabpanel" aria-label="Media archive" hidden={activeTab !== 'Media archive'}>
        {activeTab === 'Media archive' && (
          <div className="space-y-4">
            <search
              aria-label="Filter archived videos"
              className="flex flex-wrap items-center justify-between gap-3"
            >
              <div className="pill-row-balance items-center gap-1.5">
                {STATUS_FILTERS.map((f) => {
                  const active = statusFilter === f.id;
                  return (
                    <button
                      key={f.id}
                      type="button"
                      onClick={() => setStatusFilter(f.id)}
                      className={`px-2.5 h-8 rounded-md text-[12px] font-medium border transition-colors cursor-pointer ${
                        active
                          ? 'bg-[var(--ac)] text-white border-transparent'
                          : 'bg-[var(--gl)] text-[var(--mu)] border-[var(--ln)] hover:bg-[var(--gl2)] hover:text-[var(--tx)]'
                      }`}
                    >
                      {f.label}
                    </button>
                  );
                })}

                <span className="mx-1 h-4 w-px bg-[var(--ln)]" aria-hidden="true" />

                {(['ALL', '9:16', '16:9'] as const).map((fmt) => {
                  const active = formatFilter === fmt;
                  return (
                    <button
                      key={fmt}
                      type="button"
                      onClick={() => setFormatFilter(fmt)}
                      className={`px-2.5 h-8 rounded-md text-[12px] font-medium border transition-colors cursor-pointer ${
                        fmt !== 'ALL' ? 'font-mono' : ''
                      } ${
                        active
                          ? 'bg-[var(--ac)] text-white border-transparent'
                          : 'bg-[var(--gl)] text-[var(--mu)] border-[var(--ln)] hover:bg-[var(--gl2)] hover:text-[var(--tx)]'
                      }`}
                    >
                      {fmt === 'ALL' ? 'All ratios' : fmt}
                    </button>
                  );
                })}
              </div>

              <div className="flex items-center gap-2 px-3 h-8 rounded-md bg-[var(--input-bg)] border border-[var(--input-border)] focus-within:border-[var(--ac)] transition-colors min-w-[230px]">
                <Search size={14} className="text-[var(--faint)] shrink-0" />
                <input
                  type="search"
                  placeholder="Search videos"
                  className="w-full bg-transparent text-[13px] outline-none text-[var(--tx)] placeholder:text-[var(--faint)]"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
                {search && (
                  <button
                    type="button"
                    onClick={() => setSearch('')}
                    aria-label="Clear video search"
                    className="grid place-items-center w-7 h-7 -mr-1.5 rounded text-[var(--mu)] hover:text-[var(--tx)] transition-colors cursor-pointer"
                  >
                    <X size={13} />
                  </button>
                )}
              </div>
            </search>

            {isLoading ? (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
                {[...Array(3)].map((_, i) => (
                  <div key={i} className="glass-panel h-[240px]" />
                ))}
              </div>
            ) : filteredJobs.length === 0 ? (
              <EmptyState
                title="No videos match this filter"
                description="Clear the status or ratio filter, or start a new render from Create."
              />
            ) : (
              <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
                <div className="xl:col-span-8 grid grid-cols-1 sm:grid-cols-2 gap-4">
                  {filteredJobs.map((job: any, idx: number) => {
                    const videoAsset = job.assets?.find(
                      (a: any) => a.type === 'VIDEO' || a.type === 'video'
                    );
                    const videoMeta = videoAsset?.metadata || {};
                    const videoUrl = resolveVaultVideoUrl(job);
                    const genre = String(videoMeta.genre || job.config?.genre || 'auto');
                    const isSelected = screenedJob?.id === job.id;
                    const cardBannerClass =
                      genre === 'viral_edu'
                        ? 'iridescent-card-edu'
                        : genre === 'movie_cinema' || genre === 'action_hype'
                        ? 'iridescent-card-cinema'
                        : idx % 3 === 1
                        ? 'iridescent-card-edu'
                        : idx % 3 === 2
                        ? 'iridescent-card-cinema'
                        : 'iridescent-card-crime';

                    return (
                      <div
                        key={job.id}
                        onClick={() => setSelectedVaultJobId(job.id)}
                        className={`glass-panel !p-0 overflow-hidden cursor-pointer transition-colors group flex flex-col justify-between ${
                          isSelected ? '!border-[var(--ac)]' : ''
                        }`}
                      >
                        <div className={`relative h-36 ${cardBannerClass} flex items-center justify-center overflow-hidden`}>
                          <img
                            src={`/output/thumb_${job.id}_v1_16x9.jpg`}
                            alt=""
                            className="w-full h-full object-cover"
                            onError={(e) => {
                              (e.currentTarget as HTMLImageElement).style.display = 'none';
                            }}
                          />
                          <span className="preserve-white absolute top-2.5 left-2.5 text-[11px] font-mono px-2 py-0.5 rounded bg-black/65 text-white border border-white/15">
                            {job.config?.format || '9:16'}
                          </span>
                          <span className="preserve-white absolute top-2.5 right-2.5 text-[11px] font-mono px-2 py-0.5 rounded bg-black/65 text-white border border-white/15">
                            #{job.id}
                          </span>
                          <span className="preserve-white absolute bottom-2.5 left-2.5 text-[11px] font-medium px-2 py-0.5 rounded bg-black/65 text-white flex items-center gap-1">
                            <Play size={11} />
                            <span>Preview</span>
                          </span>
                          <span className="preserve-white absolute bottom-2.5 right-2.5 text-[11px] timecode px-2 py-0.5 rounded bg-black/65 text-white">
                            {videoMeta.duration
                              ? `${Math.round(videoMeta.duration)}s`
                              : job.config?.duration || '--'}
                          </span>
                        </div>

                        <div className="p-4 space-y-3 flex-1 flex flex-col justify-between">
                          <div>
                            <h3 className="font-medium text-[14px] text-[var(--tx)] line-clamp-2 leading-snug">
                              {job.niche}
                            </h3>

                            <div className="flex justify-between items-center text-[12px] mt-2">
                              <Badge
                                variant={
                                  job.status === 'PUBLISHED' || job.status === 'COMPLETED'
                                    ? 'success'
                                    : job.current_stage === 'QC1'
                                    ? 'warning'
                                    : 'info'
                                }
                              >
                                {job.status === 'PUBLISHED'
                                  ? 'Published'
                                  : job.current_stage === 'QC1'
                                  ? 'QC1 ready'
                                  : toSentenceLabel(job.current_stage, 'Ready')}
                              </Badge>
                              <span className="font-mono text-[12px] text-[var(--mu)]">
                                {resolveStyleMeta(videoMeta.unified_style || genre).shortLabel}
                              </span>
                            </div>
                          </div>

                          <div className="flex items-center justify-between gap-2 pt-2.5 border-t border-[var(--ln)]">
                            <div className="flex items-center gap-1.5">
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  navigate(`/qc1/${job.id}`);
                                }}
                                className="inline-flex items-center gap-1 text-[12px] font-medium px-2.5 h-7 rounded-md bg-[var(--gl2)] border border-[var(--input-border)] text-[var(--tx)] hover:border-[var(--ac)] transition-colors cursor-pointer"
                              >
                                <ExternalLink size={12} className="text-[var(--mu)]" />
                                <span>QC1</span>
                              </button>

                              {videoUrl && (
                                <a
                                  href={videoUrl}
                                  download={`${String(job.niche || 'video').replace(/[^a-zA-Z0-9_-]/g, '_')}_master.mp4`}
                                  onClick={(e) => e.stopPropagation()}
                                  className="inline-flex items-center gap-1 text-[12px] font-medium px-2.5 h-7 rounded-md bg-[var(--gl2)] border border-[var(--input-border)] text-[var(--tx)] hover:bg-[var(--row-hover)] transition-colors"
                                  title="Download MP4"
                                >
                                  <Download size={12} className="text-[var(--mu)]" />
                                  <span>MP4</span>
                                </a>
                              )}

                              {videoUrl && (
                                <a
                                  href={`/api/jobs/${job.id}/export`}
                                  onClick={(e) => e.stopPropagation()}
                                  className="inline-flex items-center gap-1 text-[12px] font-medium px-2.5 h-7 rounded-md bg-[var(--gl2)] border border-[var(--input-border)] text-[var(--tx)] hover:bg-[var(--row-hover)] transition-colors"
                                  title="Download export ZIP package"
                                >
                                  <Package size={12} className="text-[var(--mu)]" />
                                  <span>ZIP</span>
                                </a>
                              )}
                            </div>

                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                setJobPendingDelete(job);
                              }}
                              aria-label={`Delete video #${job.id}`}
                              title="Delete from vault"
                              className="grid place-items-center w-7 h-7 rounded-md text-[var(--mu)] hover:text-[var(--er)] hover:bg-[var(--gl2)] transition-colors cursor-pointer"
                            >
                              <Trash2 size={14} />
                            </button>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>

                {/* Right sticky Preview Monitor + Readable Fact Dossier */}
                <div className="xl:col-span-4 xl:sticky xl:top-4">
                  <div className="glass-panel p-4 space-y-3.5">
                    <div className="flex items-center justify-between">
                      <span className="text-[13px] font-medium text-[var(--tx)] flex items-center gap-2">
                        <span
                          className="tally"
                          data-state={screenedVideoUrl ? 'ok' : undefined}
                          aria-hidden="true"
                        />
                        <span>Preview monitor</span>
                      </span>
                      {screenedJob && (
                        <span className="font-mono text-[12px] text-[var(--mu)]">
                          #{screenedJob.id}
                        </span>
                      )}
                    </div>

                    {screenedJob ? (
                      <>
                        <div className="rounded-md overflow-hidden border border-[var(--ln)] bg-black flex items-center justify-center min-h-[220px] max-h-[320px]">
                          {screenedVideoUrl ? (
                            <video
                              key={screenedVideoUrl}
                              src={screenedVideoUrl}
                              poster={`/output/thumb_${screenedJob.id}_v1_16x9.jpg`}
                              controls
                              playsInline
                              className="w-full max-h-[316px] object-contain"
                            />
                          ) : (
                            <div className="p-6 text-center text-[12px] text-[#9a9b9f]">
                              Video file unavailable on disk.
                            </div>
                          )}
                        </div>

                        <div>
                          <h3 className="text-[14px] font-medium text-[var(--tx)] leading-snug">
                            {screenedJob.niche}
                          </h3>
                          <p className="text-[12px] text-[var(--mu)] mt-1 line-clamp-2">
                            {screenedVideoMeta?.script?.hook ||
                              'Mastered at -14 LUFS with burned-in karaoke captions.'}
                          </p>
                        </div>

                        {(() => {
                          const sKit = screenedVideoMeta.publishing_kit;
                          const freezes = Array.isArray(screenedVideoMeta.qa_report?.principal_picture_freezes)
                            ? screenedVideoMeta.qa_report.principal_picture_freezes.length
                            : 0;
                          return (
                            <div className="space-y-2 pt-1">
                              <div className="glass-subcard flex items-center justify-between text-[12px] font-mono px-3 py-2">
                                <span className="text-[var(--tx)]">
                                  {resolveStyleMeta(screenedVideoMeta.unified_style || screenedJob.config?.genre).shortLabel}
                                </span>
                                <Meta
                                  className={freezes === 0 ? 'text-[var(--ok)]' : 'text-[var(--wa)]'}
                                  items={
                                    freezes === 0
                                      ? ['QA passed', '0 freezes']
                                      : [`${freezes} freeze ${freezes === 1 ? 'note' : 'notes'}`]
                                  }
                                />
                              </div>

                              {screenedDossier && (
                                <div className="space-y-2">
                                  <button
                                    type="button"
                                    onClick={() => setShowDossier((prev) => !prev)}
                                    className="w-full h-8 px-3 rounded-md bg-[var(--gl2)] hover:bg-[var(--row-hover)] border border-[var(--input-border)] text-[12px] font-medium text-[var(--tx)] flex items-center justify-between gap-2 cursor-pointer transition-colors"
                                  >
                                    <span className="inline-flex items-center gap-1.5">
                                      <FileText size={12} className="text-[var(--mu)]" />
                                      <span>Research dossier</span>
                                    </span>
                                    <span className="font-mono text-[11px] text-[var(--mu)]">
                                      {showDossier ? 'Hide' : 'Read facts'}
                                    </span>
                                  </button>

                                  {showDossier && (
                                    <div className="scroll-panel-stable glass-subcard p-3 max-h-56 text-xs space-y-2">
                                      {screenedDossier.summary && (
                                        <p className="text-[var(--tx)] leading-relaxed">
                                          {screenedDossier.summary}
                                        </p>
                                      )}
                                      {Array.isArray(screenedDossier.verified_facts) &&
                                        screenedDossier.verified_facts.length > 0 && (
                                          <ul className="space-y-1 text-[var(--mu)] list-disc pl-4">
                                            {screenedDossier.verified_facts.slice(0, 6).map((fact: string, fi: number) => (
                                              <li key={fi}>{fact}</li>
                                            ))}
                                          </ul>
                                        )}
                                      {Array.isArray(screenedDossier.dates) &&
                                        screenedDossier.dates.length > 0 && (
                                          <div className="text-[11px] font-mono text-[var(--mu)]">
                                            Dates: {screenedDossier.dates.slice(0, 6).join(', ')}
                                          </div>
                                        )}
                                    </div>
                                  )}
                                </div>
                              )}

                              {sKit && (
                                <div className="grid grid-cols-2 gap-1.5">
                                  <button
                                    type="button"
                                    onClick={() => {
                                      navigator.clipboard.writeText(sKit.seo_description || '');
                                      setCopiedVaultField('seo');
                                      setTimeout(() => setCopiedVaultField(null), 2000);
                                    }}
                                    className="h-8 px-2.5 rounded-md bg-[var(--gl2)] hover:bg-[var(--row-hover)] border border-[var(--input-border)] text-[12px] font-medium text-[var(--tx)] flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
                                  >
                                    {copiedVaultField === 'seo' ? <Check size={12} /> : <Copy size={12} className="text-[var(--mu)]" />}
                                    <span>{copiedVaultField === 'seo' ? 'Copied chapters' : 'Copy chapters'}</span>
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => {
                                      navigator.clipboard.writeText(sKit.pinned_comment || '');
                                      setCopiedVaultField('pin');
                                      setTimeout(() => setCopiedVaultField(null), 2000);
                                    }}
                                    className="h-8 px-2.5 rounded-md bg-[var(--gl2)] hover:bg-[var(--row-hover)] border border-[var(--input-border)] text-[12px] font-medium text-[var(--tx)] flex items-center justify-center gap-1.5 transition-colors cursor-pointer"
                                  >
                                    {copiedVaultField === 'pin' ? <Check size={12} /> : <Copy size={12} className="text-[var(--mu)]" />}
                                    <span>{copiedVaultField === 'pin' ? 'Copied comment' : 'Pinned comment'}</span>
                                  </button>
                                </div>
                              )}
                            </div>
                          );
                        })()}

                        <div className="grid grid-cols-2 gap-2 pt-1">
                          <Button
                            type="button"
                            variant="primary"
                            onClick={() => navigate(`/qc1/${screenedJob.id}`)}
                          >
                            <ExternalLink size={13} />
                            <span>Open in QC1</span>
                          </Button>
                          <a
                            href={`/api/jobs/${screenedJob.id}/export`}
                            className="h-8 px-3 rounded-md bg-[var(--gl2)] hover:bg-[var(--row-hover)] border border-[var(--input-border)] text-[var(--tx)] font-medium text-[13px] flex items-center justify-center gap-1.5 transition-colors"
                          >
                            <Package size={13} className="text-[var(--mu)]" />
                            <span>Download ZIP</span>
                          </a>
                        </div>
                      </>
                    ) : null}
                  </div>
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Tab 2: Learned rules (left) + Editable Learned Preferences (right) */}
      <div role="tabpanel" aria-label="Learned rules" hidden={activeTab !== 'Learned rules'}>
        {activeTab === 'Learned rules' && (
          <div className="space-y-4">
            <search
              aria-label="Filter learned rules"
              className="flex flex-wrap items-center justify-between gap-3"
            >
              <div className="pill-row-balance items-center gap-1.5">
                {ruleCategories.map((cat) => {
                  const active = ruleCategoryFilter === cat;
                  return (
                    <button
                      key={cat}
                      type="button"
                      onClick={() => setRuleCategoryFilter(cat)}
                      className={`px-2.5 h-8 rounded-md text-[12px] font-medium border transition-colors cursor-pointer ${
                        active
                          ? 'bg-[var(--ac)] text-white border-transparent'
                          : 'bg-[var(--gl)] text-[var(--mu)] border-[var(--ln)] hover:bg-[var(--gl2)] hover:text-[var(--tx)]'
                      }`}
                    >
                      {cat === 'ALL' ? 'All categories' : `#${cat}`}
                    </button>
                  );
                })}
              </div>

              <div className="flex items-center gap-2 px-3 h-8 rounded-md bg-[var(--input-bg)] border border-[var(--input-border)] focus-within:border-[var(--ac)] transition-colors min-w-[240px]">
                <Search size={14} className="text-[var(--faint)] shrink-0" />
                <input
                  type="search"
                  value={ruleSearch}
                  onChange={(e) => setRuleSearch(e.target.value)}
                  placeholder="Search learned rules"
                  className="w-full bg-transparent text-[13px] outline-none text-[var(--tx)] placeholder:text-[var(--faint)]"
                />
                {ruleSearch && (
                  <button
                    type="button"
                    onClick={() => setRuleSearch('')}
                    aria-label="Clear rule search"
                    className="grid place-items-center w-7 h-7 -mr-1.5 rounded text-[var(--mu)] hover:text-[var(--tx)] transition-colors cursor-pointer"
                  >
                    <X size={13} />
                  </button>
                )}
              </div>
            </search>

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
              <div className="lg:col-span-7 glass-panel p-5 space-y-3.5">
                <div className="flex items-center justify-between pb-3 border-b border-[var(--ln)]">
                  <div>
                    <h2 className="text-[15px] font-medium text-[var(--tx)]">Learned rules</h2>
                    <p className="text-[12px] text-[var(--mu)]">
                      Corrections from chat, QC1 redos, and manual entries apply to future scripts
                    </p>
                  </div>
                  <Badge variant="neutral">{filteredRules.length} rules</Badge>
                </div>

                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    const trimmed = newRuleInput.trim();
                    if (!trimmed || teachRuleMutation.isPending) return;
                    teachRuleMutation.mutate(
                      { lesson_rule: trimmed },
                      { onSuccess: () => setNewRuleInput('') }
                    );
                  }}
                  className="flex items-center gap-2 p-1.5 rounded-md bg-[var(--input-bg)] border border-[var(--input-border)] focus-within:border-[var(--ac)] transition-colors"
                >
                  <input
                    type="text"
                    value={newRuleInput}
                    onChange={(e) => setNewRuleInput(e.target.value)}
                    placeholder="Add a permanent rule, e.g. keep headlines under 3 words"
                    className="flex-1 bg-transparent text-[13px] outline-none text-[var(--tx)] placeholder:text-[var(--faint)] px-2"
                  />
                  <Button type="submit" disabled={!newRuleInput.trim() || teachRuleMutation.isPending}>
                    <Plus size={14} />
                    <span>Add rule</span>
                  </Button>
                </form>

                {filteredRules.length === 0 ? (
                  <div className="p-8 text-center text-[13px] text-[var(--mu)]">
                    No learned rules match this filter yet. Timeline edits and QC catches appear here automatically.
                  </div>
                ) : (
                  <div className="scroll-panel-stable space-y-3 max-h-[560px] pr-1">
                    {filteredRules.map((rule, i) => (
                      <div key={i} className="glass-subcard p-4 space-y-2.5">
                        <div className="flex items-center justify-between gap-2">
                          <Badge variant="neutral">#{rule.category}</Badge>
                          <div className="flex items-center gap-2">
                            <span className="text-[12px] font-mono text-[var(--mu)]">
                              Applied {rule.occurrences}x
                            </span>
                            {rule.file && (
                              <button
                                type="button"
                                onClick={() => deleteRuleMutation.mutate(rule.file)}
                                aria-label="Delete learned rule"
                                title="Delete learned rule"
                                className="grid place-items-center w-7 h-7 rounded-md text-[var(--mu)] hover:text-[var(--er)] hover:bg-[var(--row-hover)] transition-colors cursor-pointer"
                              >
                                <Trash2 size={13} />
                              </button>
                            )}
                          </div>
                        </div>

                        <p className="text-[13px] text-[var(--tx)] leading-relaxed">{rule.lesson}</p>

                        <Progress
                          value={Number(rule.occurrences || 1)}
                          max={maxRuleHits}
                          color="var(--ac)"
                          label={`Rule recurrence weight ${rule.occurrences}`}
                        />

                        {rule.context_topic && (
                          <div className="text-[12px] text-[var(--mu)] font-mono">
                            Source: {rule.context_topic}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Editable Structured User Preferences */}
              <div className="lg:col-span-5 glass-panel p-5 space-y-4">
                <div className="flex items-center justify-between pb-3 border-b border-[var(--ln)]">
                  <div>
                    <h2 className="text-[15px] font-medium text-[var(--tx)]">
                      Editable preferences
                    </h2>
                    <p className="text-[12px] text-[var(--mu)]">
                      Deterministic rules enforced on every generated beat
                    </p>
                  </div>
                  {prefsSavedMsg && (
                    <span className="text-xs text-[var(--ok)]">{prefsSavedMsg}</span>
                  )}
                </div>

                <div className="space-y-3 text-xs">
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label htmlFor="pref-max-words" className="text-[var(--mu)] block mb-1">
                        Max headline words
                      </label>
                      <input
                        id="pref-max-words"
                        type="number"
                        min={2}
                        max={10}
                        value={prefMaxWords}
                        onChange={(e) => setPrefMaxWords(e.target.value)}
                        placeholder="Auto"
                        className="glass-input w-full px-3 h-8 text-xs font-mono"
                      />
                    </div>
                    <div>
                      <label htmlFor="pref-max-dur" className="text-[var(--mu)] block mb-1">
                        Max beat duration (sec)
                      </label>
                      <input
                        id="pref-max-dur"
                        type="number"
                        step="0.2"
                        min={0.8}
                        max={6.0}
                        value={prefMaxDur}
                        onChange={(e) => setPrefMaxDur(e.target.value)}
                        placeholder="Auto"
                        className="glass-input w-full px-3 h-8 text-xs font-mono"
                      />
                    </div>
                  </div>

                  <div>
                    <label htmlFor="pref-grade" className="text-[var(--mu)] block mb-1">
                      Preferred color grade
                    </label>
                    <select
                      id="pref-grade"
                      value={prefGrade}
                      onChange={(e) => setPrefGrade(e.target.value)}
                      className="glass-input w-full px-3 h-8 text-xs"
                    >
                      {GRADE_OPTIONS.map((g) => (
                        <option key={g.id} value={g.id}>
                          {g.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label htmlFor="pref-voice" className="text-[var(--mu)] block mb-1">
                      Preferred narrator voice
                    </label>
                    <select
                      id="pref-voice"
                      value={prefVoice}
                      onChange={(e) => setPrefVoice(e.target.value)}
                      className="glass-input w-full px-3 h-8 text-xs"
                    >
                      {VOICE_OPTIONS.map((v) => (
                        <option key={v.id} value={v.id}>
                          {v.label}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <span className="text-[var(--mu)] block mb-1.5">Banned card templates</span>
                    <div className="flex flex-wrap gap-1.5">
                      {TEMPLATE_OPTIONS.map((tmpl) => {
                        const isBanned = prefBannedTemplates.includes(tmpl);
                        return (
                          <button
                            key={tmpl}
                            type="button"
                            onClick={() => toggleBannedTemplate(tmpl)}
                            className={`px-2 py-1 rounded text-[11px] font-mono border cursor-pointer transition-colors ${
                              isBanned
                                ? 'bg-red-500/15 border-red-500/40 text-[var(--er)]'
                                : 'bg-[var(--gl2)] border-[var(--ln)] text-[var(--mu)] hover:text-[var(--tx)]'
                            }`}
                          >
                            {tmpl}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                </div>

                <div className="pt-2 border-t border-[var(--ln)] flex items-center justify-between gap-2">
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={async () => {
                      setPrefMaxWords('');
                      setPrefMaxDur('');
                      setPrefGrade('');
                      setPrefVoice('');
                      setPrefBannedTemplates([]);
                      await updatePrefsMutation.mutateAsync({
                        max_headline_words: null,
                        max_beat_duration: null,
                        preferred_grade: null,
                        preferred_voice: null,
                        banned_templates: []
                      });
                      setPrefsSavedMsg('Preferences cleared');
                      setTimeout(() => setPrefsSavedMsg(null), 2500);
                    }}
                  >
                    Reset all
                  </Button>
                  <Button
                    type="button"
                    variant="primary"
                    disabled={updatePrefsMutation.isPending}
                    onClick={handleSavePrefs}
                  >
                    {updatePrefsMutation.isPending ? 'Saving...' : 'Save preferences'}
                  </Button>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Tab 3: 5-house dataset */}
      <div role="tabpanel" aria-label="5-house dataset" hidden={activeTab !== '5-house dataset'}>
        {activeTab === '5-house dataset' && (
          <div className="space-y-5">
            <div className="glass-panel p-4 flex flex-col md:flex-row md:items-center justify-between gap-3">
              <div className="space-y-1 min-w-0">
                <div className="flex items-center gap-2.5 flex-wrap">
                  <span
                    className="tally"
                    data-state={
                      isAtMilestone || isPausedForRender
                        ? 'warn'
                        : isHarvesterLive
                        ? 'ok'
                        : undefined
                    }
                    aria-hidden="true"
                  />
                  <span className="text-[14px] font-medium text-[var(--tx)]">Harvester</span>
                  <Badge
                    variant={
                      isAtMilestone
                        ? 'warning'
                        : isPausedForRender
                        ? 'warning'
                        : isHarvesterLive
                        ? 'success'
                        : 'neutral'
                    }
                  >
                    {isAtMilestone
                      ? 'Checkpoint reached'
                      : isPausedForRender
                      ? 'Paused for render'
                      : isHarvesterLive
                      ? 'Harvesting'
                      : 'Idle'}
                  </Badge>
                  <span className="text-[12px] timecode text-[var(--mu)]">
                    {qData ? totalRecords.toLocaleString() : '--'} /{' '}
                    {masterTarget > 0 ? masterTarget.toLocaleString() : '--'} total target
                  </span>
                </div>
                {lastHarvested && (
                  <div className="text-[12px] text-[var(--mu)] truncate max-w-3xl">
                    <Meta
                      items={[
                        <>
                          Latest:{' '}
                          <span className="font-medium text-[var(--tx)]">
                            {toSentenceLabel(lastHarvested.house)}
                          </span>{' '}
                          / {lastHarvested.sub_room}
                        </>,
                        `"${lastHarvested.preview}"`
                      ]}
                    />
                  </div>
                )}
              </div>

              {isAtMilestone && (
                <Button
                  type="button"
                  variant="primary"
                  onClick={() => continueMilestoneMutation.mutate()}
                  disabled={continueMilestoneMutation.isPending}
                >
                  <span>
                    {qData?.milestone_step
                      ? `Advance milestone (+${qData.milestone_step.toLocaleString()})`
                      : 'Advance next milestone'}
                  </span>
                  <ArrowRight size={13} />
                </Button>
              )}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {Object.entries(houses).map(([houseKey, houseVal]: [string, any], hIdx) => {
                const count = houseVal?.count ?? 0;
                const housePhaseTarget = Math.max(1, Math.round(milestoneCap / 5));
                const masterHouseTarget = houseVal?.target ?? housePhaseTarget;
                const isFull = houseVal?.status === 'FULL' || (masterHouseTarget > 0 && count >= masterHouseTarget);
                const subRooms = houseVal?.sub_rooms || {};
                const title = toSentenceLabel(houseKey, `House ${hIdx + 1}`);

                return (
                  <div key={houseKey} className="glass-panel p-5 flex flex-col justify-between gap-4">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="text-[12px] text-[var(--mu)]">House {hIdx + 1}</span>
                          <Badge variant={isFull ? 'warning' : 'success'}>
                            {isFull ? 'Full' : 'Open'}
                          </Badge>
                        </div>
                        <h3 className="text-[15px] font-medium text-[var(--tx)] mt-1.5 truncate">
                          {title}
                        </h3>
                        <div className="timecode text-[12px] text-[var(--mu)] mt-1">
                          <span className="text-[15px] font-medium text-[var(--tx)]">
                            {count.toLocaleString()}
                          </span>{' '}
                          / {housePhaseTarget.toLocaleString()} phase cap
                        </div>
                      </div>

                      <ProgressRing
                        value={count}
                        max={housePhaseTarget}
                        size={54}
                        color={isFull ? 'var(--wa)' : 'var(--ac)'}
                        label={`${title} phase quota progress`}
                      />
                    </div>

                    {Object.keys(subRooms).length > 0 && (
                      <div className="pt-3 border-t border-[var(--ln)] pill-row-balance gap-1.5">
                        {Object.entries(subRooms).map(([srKey, srVal]: [string, any]) => (
                          <span
                            key={srKey}
                            className="text-[12px] font-mono px-2 py-0.5 rounded bg-[var(--gl2)] text-[var(--mu)]"
                          >
                            {srKey}:{' '}
                            <span className="font-medium text-[var(--tx)]">
                              {(srVal?.count ?? 0).toLocaleString()}
                            </span>
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>

      <ConfirmDialog
        isOpen={Boolean(jobPendingDelete)}
        title={jobPendingDelete ? `Delete video #${jobPendingDelete.id}?` : 'Delete video?'}
        description={
          jobPendingDelete
            ? `Remove "${jobPendingDelete.niche}" from the vault?`
            : 'Remove this video from the vault?'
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
  );
}
