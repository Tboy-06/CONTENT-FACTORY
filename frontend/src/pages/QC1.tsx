import { useState, useMemo, useEffect, useRef, ChangeEvent } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  RotateCw,
  RotateCcw,
  Mic,
  Check,
  MoreHorizontal,
  Eye,
  EyeOff,
  ExternalLink,
  Loader2,
  Download,
  Upload,
  Copy,
  Clapperboard,
  Zap,
  Package,
  Volume2,
  Minus,
  Plus,
  X
} from 'lucide-react';
import {
  useJobs,
  useRerollVisual,
  useRegenerateAudio,
  usePublishJob,
  useUploadAnchor,
  useUploadCustomSceneMedia,
  useJobThumbnails,
  useRegenerateThumbnails,
  useGenerateBeatVideo,
  useManifestHistory,
  useRollbackManifest,
  useJobPublishingKit,
  useRenderFullDocumentary,
  usePreviewFingerprint,
  useRejectAndRedoJob
} from '../api/client';
import { Button, Badge, Card, Tabs, Meta, ActionMenu } from '../components/ui';
import { resolveStyleMeta, formatClientFiveBlockPrompt } from '../lib/directorStyles';
import SafeZoneOverlay, { type SafeZonePlatform } from '../components/SafeZoneOverlay';
import VideoStudioModal from '../components/VideoStudioModal';
import DirectorChatDrawer from '../components/DirectorChatDrawer';

export default function QC1() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { data: jobs = [] } = useJobs();

  const [workspaceTab, setWorkspaceTab] = useState('Storyboard & beats');
  const [showSafeZone, setShowSafeZone] = useState(true);
  const [safeZonePlatform, setSafeZonePlatform] = useState<SafeZonePlatform>('TikTok');
  const [isStudioOpen, setIsStudioOpen] = useState(false);
  const [isDirectorChatOpen, setIsDirectorChatOpen] = useState(false);
  const [overrideVideoUrl, setOverrideVideoUrl] = useState<string | null>(null);
  const [thumbAspect, setThumbAspect] = useState<'16:9' | '9:16'>('16:9');
  const [kitTab, setKitTab] = useState('Covers & titles');
  const [copiedTitleIdx, setCopiedTitleIdx] = useState<number | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [editedScenes, setEditedScenes] = useState<any[]>([]);
  const [hasUnsavedEdits, setHasUnsavedEdits] = useState(false);
  const [activeRerollingIndex, setActiveRerollingIndex] = useState<number | null>(null);
  const [isPublishing, setIsPublishing] = useState(false);
  const [publishedStatus, setPublishedStatus] = useState<string | null>(null);

  const rerollMutation = useRerollVisual();
  const audioMutation = useRegenerateAudio();
  const publishMutation = usePublishJob();
  const uploadAnchorMutation = useUploadAnchor();
  const uploadCustomMediaMutation = useUploadCustomSceneMedia();
  const { data: thumbnailData, isLoading: isThumbLoading } = useJobThumbnails(id);
  const { data: pubKitResp } = useJobPublishingKit(id);
  const renderFullMutation = useRenderFullDocumentary();
  const previewFingerprintQuery = usePreviewFingerprint(id);
  const rejectRedoMutation = useRejectAndRedoJob();
  const [showRedoDrawer, setShowRedoDrawer] = useState(false);
  const [redoFeedback, setRedoFeedback] = useState('');
  const [redoSuccessMsg, setRedoSuccessMsg] = useState<string | null>(null);
  const regenerateThumbsMutation = useRegenerateThumbnails();
  const generateBeatVideoMutation = useGenerateBeatVideo();
  const { data: manifestHistoryData } = useManifestHistory(id);
  const rollbackMutation = useRollbackManifest();
  const historyVersions = manifestHistoryData?.versions || [];
  const latestUndoVersion =
    historyVersions.length > 0 ? historyVersions[historyVersions.length - 1] : null;
  const [anchorUploadMsg, setAnchorUploadMsg] = useState<string | null>(null);
  const [activeUploadingIndex, setActiveUploadingIndex] = useState<number | null>(null);
  const [activeAiVideoIndex, setActiveAiVideoIndex] = useState<number | null>(null);
  const [flowHandoffMap, setFlowHandoffMap] = useState<
    Record<number, { prompt: string; image_path?: string; flow_url?: string; reason?: string }>
  >({});
  const [copiedFlowIdx, setCopiedFlowIdx] = useState<number | null>(null);
  const [currentTime, setCurrentTime] = useState(0);
  const [selectedBeatIdx, setSelectedBeatIdx] = useState(0);
  const videoRef = useRef<HTMLVideoElement | null>(null);

  const job = useMemo(() => jobs.find((j: any) => String(j.id) === id), [jobs, id]);

  const videoAsset = job?.assets?.find((a: any) => a.type === 'VIDEO' || a.type === 'video');
  const jobMeta = videoAsset?.metadata || {};
  const videoUrl =
    jobMeta.video_url ||
    (videoAsset?.path ? `/output/${videoAsset.path.split(/[\\/]/).pop()}` : null);
  const activeVideoUrl = overrideVideoUrl || videoUrl;
  const rawScenes = jobMeta.scenes || [];
  const displayScenes = editedScenes.length > 0 ? editedScenes : rawScenes;

  const beatTimings = useMemo(() => {
    let cursor = 0;
    return displayScenes.map((sc: any) => {
      const start =
        typeof sc.start_time === 'number'
          ? sc.start_time
          : typeof sc.start === 'number'
          ? sc.start
          : cursor;
      const dur = Number(sc.duration) || 3.0;
      const end =
        typeof sc.end_time === 'number'
          ? sc.end_time
          : typeof sc.end === 'number'
          ? sc.end
          : start + dur;
      cursor = end;
      return { start, end, dur };
    });
  }, [displayScenes]);

  useEffect(() => {
    if (rawScenes.length > 0 && !hasUnsavedEdits) {
      setEditedScenes(rawScenes);
    }
  }, [id, activeVideoUrl, job, hasUnsavedEdits]);

  useEffect(() => {
    if (selectedBeatIdx >= displayScenes.length && displayScenes.length > 0) {
      setSelectedBeatIdx(0);
    }
  }, [displayScenes.length, selectedBeatIdx]);

  const formatTimecode = (sec: number) => {
    const safe = Math.max(0, Number.isFinite(sec) ? sec : 0);
    const mins = Math.floor(safe / 60);
    const rem = safe - mins * 60;
    const whole = Math.floor(rem);
    const tenths = Math.floor((rem - whole + 1e-6) * 10);
    return `${String(mins).padStart(2, '0')}:${String(whole).padStart(2, '0')}.${tenths}`;
  };

  const seekToBeat = (idx: number) => {
    const bounded = Math.max(0, Math.min(displayScenes.length - 1, idx));
    setSelectedBeatIdx(bounded);
    const timing = beatTimings[bounded];
    if (timing) {
      setCurrentTime(timing.start);
      if (videoRef.current) {
        videoRef.current.currentTime = timing.start;
      }
    }
  };

  // Keyboard transport shortcuts: Space = play/pause, Left/Right = step beats
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement | null;
      const tag = target?.tagName || '';
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || target?.isContentEditable) {
        return;
      }
      if (isStudioOpen || isDirectorChatOpen) return;

      if (e.code === 'Space' && videoRef.current) {
        e.preventDefault();
        if (videoRef.current.paused) {
          videoRef.current.play().catch(() => {});
        } else {
          videoRef.current.pause();
        }
      } else if (e.key === 'ArrowRight' && displayScenes.length > 0) {
        e.preventDefault();
        seekToBeat(selectedBeatIdx + 1);
      } else if (e.key === 'ArrowLeft' && displayScenes.length > 0) {
        e.preventDefault();
        seekToBeat(selectedBeatIdx - 1);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [displayScenes.length, selectedBeatIdx, isStudioOpen, isDirectorChatOpen, beatTimings]);

  const handleVideoTimeUpdate = () => {
    const el = videoRef.current;
    if (!el) return;
    const t = el.currentTime;
    setCurrentTime(t);
    if (beatTimings.length > 0) {
      const foundIdx = beatTimings.findIndex((b: { start: number; end: number }, i: number) =>
        i === beatTimings.length - 1 ? t >= b.start : t >= b.start && t < b.end
      );
      if (foundIdx !== -1 && foundIdx !== selectedBeatIdx) {
        setSelectedBeatIdx(foundIdx);
      }
    }
  };

  if (!job) {
    // The page's own shape while it loads (shadcn/ui Skeleton), so nothing jumps when it arrives.
    return (
      <div role="status" aria-label={`Loading the storyboard for video ${id}`} className="space-y-6">
        <div className="space-y-2">
          <div className="skeleton h-7 w-56" />
          <div className="skeleton h-4 w-80" />
        </div>
        <div className="skeleton h-14 w-full" />
        <div className="grid grid-cols-1 lg:grid-cols-[360px_1fr] gap-6 items-start">
          <div className="skeleton aspect-[9/16] w-full" />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="glass-panel p-4 space-y-3">
                <div className="skeleton h-4 w-24" />
                <div className="flex gap-3">
                  <div className="skeleton h-24 w-16 shrink-0" />
                  <div className="flex-1 space-y-2">
                    <div className="skeleton h-3 w-full" />
                    <div className="skeleton h-3 w-4/5" />
                    <div className="skeleton h-3 w-3/5" />
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    );
  }

  const isPublished = job.current_stage === 'PUBLISHED' || job.status === 'PUBLISHED';
  const isReadyToPublish =
    !!publishedStatus ||
    job.current_stage === 'READY_TO_PUBLISH' ||
    job.status === 'COMPLETED';
  const stylePreset = jobMeta.style_preset || job.config?.style_preset || 'Dark Documentary';
  const voiceName = jobMeta.voice || job.config?.voice || 'en-US-AndrewMultilingualNeural';
  const formatVoiceShort = (v: string) => {
    if (!v) return 'Andrew Multilingual';
    if (v === 'am_michael' || v.includes('kokoro')) return 'Michael (offline)';
    const seg = v.split('-')[2];
    return seg ? seg.replace('MultilingualNeural', ' Multilingual').replace('Neural', '') : v;
  };
  const totalDuration = jobMeta.duration
    ? `${Math.round(jobMeta.duration)}s`
    : job.config?.duration || 'Pending';

  const currentStyleId =
    jobMeta.unified_style || job.config?.unified_style || jobMeta.genre || job.config?.genre || 'auto';
  const styleMeta = resolveStyleMeta(currentStyleId);

  const isPreviewSample = Boolean(jobMeta.is_preview_sample || job.config?.preview_sample);
  // One accent button on the page: the next step for this video.
  const primaryAction: 'resync' | 'renderFull' | 'pack' = hasUnsavedEdits
    ? 'resync'
    : isPreviewSample
    ? 'renderFull'
    : 'pack';
  const previewFingerprint = previewFingerprintQuery.data ?? null;
  const fullTargetDuration =
    jobMeta.full_target_duration || job.config?.full_target_duration || job.config?.duration || '60s';

  const qaReport = jobMeta.qa_report || null;
  // Result of checking the encoded MP4 for picture, sync, captions, SFX and music.
  const deliveryCheck: {
    ok: boolean;
    items: Record<string, { status: 'pass' | 'fail' | 'not_checked'; detail: string }>;
  } | null = jobMeta.delivery_check || null;
  const deliveryLabels: Record<string, string> = {
    picture: 'Picture',
    sound_sync: 'Sound sync',
    captions: 'Captions',
    sfx: 'Sound effects',
    music: 'Music',
  };
  const freezeCount = Array.isArray(qaReport?.principal_picture_freezes)
    ? qaReport.principal_picture_freezes.length
    : 0;
  // No measurement means no number: showing the -14 target as if it were measured hid real misses.
  const lufsVal =
    typeof qaReport?.integrated_lufs === 'number' ? `${qaReport.integrated_lufs.toFixed(1)} LUFS` : 'Not measured';
  const selfHealedCount = Array.isArray(qaReport?.self_healed_beats)
    ? qaReport.self_healed_beats.length
    : 0;
  // Frozen shots that were found but already repaired don't need the reviewer's attention.
  const openFreezeCount = Math.max(0, freezeCount - selfHealedCount);
  const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

  const pubKit = jobMeta.publishing_kit || pubKitResp?.publishing_kit || null;

  const copyTextWithKey = (key: string, val: string) => {
    navigator.clipboard.writeText(val);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(null), 2000);
  };

  const handleSceneTextChange = (index: number, newText: string) => {
    setHasUnsavedEdits(true);
    setEditedScenes((prev) => {
      const updated = [...prev];
      if (updated[index]) {
        updated[index] = { ...updated[index], text: newText };
      }
      return updated;
    });
  };

  const handleScenePromptChange = (index: number, newPrompt: string) => {
    setHasUnsavedEdits(true);
    setEditedScenes((prev) => {
      const updated = [...prev];
      if (updated[index]) {
        updated[index] = { ...updated[index], prompt: newPrompt };
      }
      return updated;
    });
  };

  const handleSceneSearchChange = (index: number, newQuery: string) => {
    setHasUnsavedEdits(true);
    setEditedScenes((prev) => {
      const updated = [...prev];
      if (updated[index]) {
        updated[index] = { ...updated[index], search_query: newQuery };
      }
      return updated;
    });
  };

  const handleSceneDurationDelta = (index: number, delta: number) => {
    setHasUnsavedEdits(true);
    setEditedScenes((prev) => {
      const updated = [...prev];
      if (updated[index]) {
        const cur = Number(updated[index].duration) || 3.0;
        updated[index] = {
          ...updated[index],
          duration: Math.max(0.8, Math.min(12.0, Number((cur + delta).toFixed(1))))
        };
      }
      return updated;
    });
  };

  const handleDiscardEdits = () => {
    setEditedScenes(rawScenes);
    setHasUnsavedEdits(false);
  };

  const handleRerollVisual = async (sceneIndex: number) => {
    if (!id || activeRerollingIndex !== null) return;
    setActiveRerollingIndex(sceneIndex);
    const targetScene = displayScenes[sceneIndex];

    try {
      const res = await rerollMutation.mutateAsync({
        jobId: id,
        sceneIndex,
        customPrompt: targetScene?.prompt,
        searchQuery: targetScene?.search_query,
        stylePreset
      });

      if (res?.scene) {
        setEditedScenes((prev) => {
          const updated = [...prev];
          updated[sceneIndex] = res.scene;
          return updated;
        });
      }
    } catch (e) {
      console.error('Failed to reroll visual:', e);
    } finally {
      setActiveRerollingIndex(null);
    }
  };

  const handleGenerateBeatAiVideo = async (sceneIndex: number) => {
    if (!id || activeAiVideoIndex !== null) return;
    setActiveAiVideoIndex(sceneIndex);
    const targetScene = displayScenes[sceneIndex];
    const promptToUse =
      targetScene?.five_block_prompt ||
      targetScene?.prompt ||
      `${targetScene?.text || job.niche}, ${stylePreset}`;

    try {
      const res = await generateBeatVideoMutation.mutateAsync({
        jobId: id,
        beatId: sceneIndex,
        prompt: promptToUse,
        imagePath: targetScene?.image_path,
        duration: Number(targetScene?.duration || 4.0),
        engine: 'hf_ltx25'
      });

      if (res?.status === 'success' && res?.scene) {
        setEditedScenes((prev) => {
          const updated = [...prev];
          updated[sceneIndex] = res.scene;
          return updated;
        });
        if (res.video_url) {
          setOverrideVideoUrl(res.video_url);
        }
        setFlowHandoffMap((prev) => {
          const next = { ...prev };
          delete next[sceneIndex];
          return next;
        });
      } else if (res?.flow_handoff) {
        setFlowHandoffMap((prev) => ({
          ...prev,
          [sceneIndex]: { ...res.flow_handoff, reason: res.reason }
        }));
      }
    } catch (e: any) {
      setFlowHandoffMap((prev) => ({
        ...prev,
        [sceneIndex]: {
          prompt: promptToUse,
          image_path: targetScene?.image_path,
          flow_url: 'https://labs.google/fx/tools/flow',
          reason: e?.message || 'ZeroGPU busy'
        }
      }));
    } finally {
      setActiveAiVideoIndex(null);
    }
  };

  const handleUploadCustomMedia = async (index: number, e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !id) return;
    setActiveUploadingIndex(index);
    try {
      const res = await uploadCustomMediaMutation.mutateAsync({
        jobId: id,
        sceneIndex: index,
        file
      });
      if (res?.scene) {
        setEditedScenes((prev) => {
          const updated = [...prev];
          updated[index] = { ...updated[index], ...res.scene };
          return updated;
        });
      }
    } catch (err) {
      console.error('Failed to upload custom media:', err);
    } finally {
      setActiveUploadingIndex(null);
      e.target.value = '';
    }
  };

  const handleRegenerateAudio = async () => {
    if (!id || audioMutation.isPending) return;
    try {
      const res = await audioMutation.mutateAsync({
        jobId: id,
        voice: voiceName,
        scenes: displayScenes
      });
      if (res?.video_url) {
        setOverrideVideoUrl(res.video_url);
      }
      setHasUnsavedEdits(false);
    } catch (e) {
      console.error('Failed to regenerate audio:', e);
    }
  };

  const handlePublish = async () => {
    if (!id || isPublishing) return;
    setIsPublishing(true);
    try {
      const res = await publishMutation.mutateAsync({
        jobId: id,
        platforms: ['TikTok', 'YouTube Shorts', 'Instagram Reels']
      });
      setPublishedStatus(res.message || 'Ready to publish');
    } catch (e) {
      console.error(e);
    } finally {
      setIsPublishing(false);
    }
  };

  const abTitles: string[] =
    pubKit?.ab_titles?.length > 0
      ? pubKit.ab_titles
      : thumbnailData?.ab_titles && thumbnailData.ab_titles.length > 0
      ? thumbnailData.ab_titles
      : [
          `${job.niche}: The Documented File`,
          `Inside ${job.niche} (Full Breakdown)`,
          `What Happened During ${job.niche}`
        ];

  return (
    <div className="min-h-full flex flex-col pb-12 max-w-7xl mx-auto space-y-5">
      {/* Top Header */}
      <div className="flex justify-between items-center flex-wrap gap-3 pb-4 border-b border-[var(--ln)]">
        <div>
          <div className="flex items-center flex-wrap gap-2">
            <h1 className="text-xl font-medium tracking-tight text-[var(--tx)]">{job.niche}</h1>
            {isPreviewSample ? (
              <Badge variant="warning">
                <span className="tally" data-state="warn" aria-hidden="true" />
                <span>20s sample</span>
              </Badge>
            ) : isPublished ? (
              <Badge variant="success">
                <span className="tally" data-state="ok" aria-hidden="true" />
                <span>Published</span>
              </Badge>
            ) : isReadyToPublish ? (
              <Badge variant="success">
                <span className="tally" data-state="ok" aria-hidden="true" />
                <span>Ready to publish</span>
              </Badge>
            ) : (
              <Badge variant="neutral">
                <span className="tally" data-state="live" aria-hidden="true" />
                <span>Needs review</span>
              </Badge>
            )}
            {jobMeta.fact_dossier && <Badge variant="neutral">Sources attached</Badge>}
            <Badge variant="neutral">{styleMeta.shortLabel}</Badge>
            {openFreezeCount > 0 && (
              <Badge variant="warning">
                <span className="tally" data-state="warn" aria-hidden="true" />
                <span>{plural(openFreezeCount, 'frozen shot', 'frozen shots')}</span>
              </Badge>
            )}
          </div>
          <div className="text-xs text-[var(--mu)] mt-1">
            <Meta
              items={[
                <span className="font-mono">Job #{job.id}</span>,
                stylePreset,
                <span className="timecode">{totalDuration}</span>,
                `Voice: ${formatVoiceShort(voiceName)}`
              ]}
            />
          </div>
        </div>

        <div className="flex items-center flex-wrap gap-2">
          <Button
            type="button"
            variant="secondary"
            onClick={() => setIsDirectorChatOpen(true)}
            title="Open director drawer"
          >
            <Clapperboard size={14} className="text-[var(--mu)]" />
            <span>Director</span>
          </Button>

          <Button
            type="button"
            variant="secondary"
            onClick={() => setShowRedoDrawer((prev) => !prev)}
            title="Save a permanent rule to memory and re-render"
          >
            <RotateCcw size={14} className="text-[var(--mu)]" />
            <span>Learn &amp; redo</span>
          </Button>

          {latestUndoVersion && (
            <Button
              type="button"
              variant="secondary"
              onClick={async () => {
                if (!id || rollbackMutation.isPending) return;
                try {
                  const res = await rollbackMutation.mutateAsync({
                    jobId: id,
                    version: latestUndoVersion.version,
                    reRender: true
                  });
                  if (res?.video_url) {
                    setOverrideVideoUrl(res.video_url);
                  }
                } catch (err) {
                  console.error('Rollback failed:', err);
                }
              }}
              disabled={rollbackMutation.isPending}
              title={`Revert timeline to snapshot v${latestUndoVersion.version} (${latestUndoVersion.action_label})`}
            >
              {rollbackMutation.isPending ? (
                <Loader2 size={13} className="animate-spin text-[var(--mu)]" />
              ) : (
                <RotateCcw size={13} className="text-[var(--mu)]" />
              )}
              <span>
                {rollbackMutation.isPending ? 'Reverting...' : `Undo (v${latestUndoVersion.version})`}
              </span>
            </Button>
          )}

          <Button type="button" variant="secondary" onClick={() => setIsStudioOpen(true)}>
            <ExternalLink size={14} className="text-[var(--mu)]" />
            <span>Shot inspector</span>
          </Button>
        </div>
      </div>

      {showRedoDrawer && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const txt = redoFeedback.trim();
            if (!txt || !id || rejectRedoMutation.isPending) return;
            rejectRedoMutation.mutate(
              { jobId: id, reason: txt, auto_redo: true },
              {
                onSuccess: () => {
                  setRedoSuccessMsg(`Learned rule ("${txt}") saved to memory. Re-rendering job #${id}...`);
                  setRedoFeedback('');
                  setShowRedoDrawer(false);
                }
              }
            );
          }}
          className="glass-panel p-4 flex flex-col sm:flex-row items-stretch sm:items-center gap-3"
        >
          <div className="flex-1 space-y-1">
            <div className="text-[13px] font-medium text-[var(--tx)]">
              Save learned rule and re-render
            </div>
            <input
              type="text"
              value={redoFeedback}
              onChange={(e) => setRedoFeedback(e.target.value)}
              placeholder="Describe what to fix and remember for future renders (e.g. max 3-word headlines, cuts under 2.2s, teal_split grade)"
              className="glass-input w-full px-3 py-2 text-[13px]"
            />
          </div>
          <Button type="submit" disabled={!redoFeedback.trim() || rejectRedoMutation.isPending}>
            <RotateCw size={13} className={rejectRedoMutation.isPending ? 'animate-spin' : ''} />
            <span>{rejectRedoMutation.isPending ? 'Saving & re-rendering...' : 'Save rule & redo'}</span>
          </Button>
        </form>
      )}

      {redoSuccessMsg && (
        <div className="glass-panel px-4 py-2 text-[13px] text-[var(--tx)] flex items-center justify-between gap-2">
          <span className="flex items-center gap-2">
            <span className="tally" data-state="ok" aria-hidden="true" />
            <span>{redoSuccessMsg}</span>
          </span>
          <button
            type="button"
            onClick={() => setRedoSuccessMsg(null)}
            aria-label="Dismiss notice"
            className="w-7 h-7 grid place-items-center rounded-md text-[var(--mu)] hover:text-[var(--tx)] hover:bg-[var(--gl2)] transition-colors cursor-pointer"
          >
            <X size={14} />
          </button>
        </div>
      )}

      {isPreviewSample && (
        <div className="glass-panel p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="space-y-0.5">
            <div className="text-[13px] font-medium text-[var(--tx)] flex items-center gap-2">
              <span className="tally" data-state="warn" aria-hidden="true" />
              <span>20s sample ready for review</span>
            </div>
            <p className="text-xs text-[var(--mu)]">
              Check the opening hook, voice cadence, and {styleMeta.shortLabel} treatment before encoding the full {fullTargetDuration} master.
            </p>
          </div>
          <Button
            type="button"
            variant={primaryAction === 'renderFull' ? 'primary' : 'secondary'}
            disabled={renderFullMutation.isPending || !previewFingerprint}
            title={previewFingerprint ? undefined : 'The sample is still loading or its files are missing'}
            onClick={async () => {
              if (!id || !previewFingerprint) return;
              await renderFullMutation.mutateAsync({ jobId: id, previewFingerprint });
              navigate('/pipeline');
            }}
            className="shrink-0"
          >
            {renderFullMutation.isPending ? (
              <Loader2 size={14} className="animate-spin" />
            ) : (
              <Zap size={14} />
            )}
            <span>
              {renderFullMutation.isPending
                ? 'Starting full render...'
                : `Approve & render full (${fullTargetDuration})`}
            </span>
          </Button>
        </div>
      )}

      {/* Main Grid: Sticky Left Monitor + Beat Strip | Right Tabbed Workspace (Storyboard | Publishing Kit) */}
      <div className="grid grid-cols-1 lg:grid-cols-[360px_1fr] gap-6 items-start">
        <div className="flex flex-col items-stretch space-y-3 lg:sticky lg:top-6 lg:max-h-[calc(100dvh-8rem)] lg:overflow-y-auto scroll-panel-stable">
          {(() => {
            const isWidescreen =
              job.config?.format === '16:9' || (job.config as any)?.aspect_ratio === '16:9';
            const totalCalcEnd =
              beatTimings.length > 0 ? beatTimings[beatTimings.length - 1].end : 0;

            return (
              <>
                <div className="glass-panel p-3 space-y-2.5">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div className="flex items-center gap-2 text-xs text-[var(--mu)]">
                      <span
                        className="tally"
                        data-state={activeVideoUrl ? 'ok' : 'live'}
                        aria-hidden="true"
                      />
                      <span className="font-medium text-[var(--tx)]">
                        {isWidescreen ? '16:9 monitor' : '9:16 monitor'}
                      </span>
                      <span className="timecode text-[var(--mu)]">
                        {formatTimecode(currentTime)}
                        {totalCalcEnd > 0 ? ` / ${formatTimecode(totalCalcEnd)}` : ''}
                      </span>
                    </div>

                    {!isWidescreen && (
                      <div className="flex items-center gap-1">
                        {showSafeZone && (
                          <div
                            role="group"
                            aria-label="Safe zone platform"
                            className="inline-flex items-center rounded-md bg-[var(--gl2)] border border-[var(--input-border)] p-0.5 text-[11px]"
                          >
                            {(['TikTok', 'Shorts', 'Reels'] as const).map((plat) => (
                              <button
                                key={plat}
                                type="button"
                                onClick={() => setSafeZonePlatform(plat)}
                                className={`px-1.5 py-0.5 rounded cursor-pointer transition-colors ${
                                  safeZonePlatform === plat
                                    ? 'seg-on'
                                    : 'text-[var(--mu)] hover:text-[var(--tx)]'
                                }`}
                              >
                                {plat}
                              </button>
                            ))}
                          </div>
                        )}
                        <button
                          type="button"
                          onClick={() => setShowSafeZone(!showSafeZone)}
                          aria-label={showSafeZone ? 'Hide safe zone overlay' : 'Show safe zone overlay'}
                          title={showSafeZone ? 'Hide safe zone overlay' : 'Show safe zone overlay'}
                          className={`grid place-items-center w-7 h-7 rounded-md border transition-colors cursor-pointer ${
                            showSafeZone
                              ? 'bg-[var(--ac-soft)] text-[var(--tx)] border-[var(--ac)]'
                              : 'bg-[var(--gl2)] text-[var(--mu)] border-[var(--input-border)] hover:text-[var(--tx)]'
                          }`}
                        >
                          {showSafeZone ? <Eye size={13} /> : <EyeOff size={13} />}
                        </button>
                      </div>
                    )}
                  </div>

                  {isWidescreen ? (
                    <div className="relative w-full aspect-video rounded-md p-1 bg-[var(--slab)] border border-[var(--ln)] flex items-center justify-center overflow-hidden">
                      <div className="relative w-full h-full rounded overflow-hidden bg-black flex items-center justify-center">
                        {activeVideoUrl ? (
                          <video
                            ref={videoRef}
                            controls
                            playsInline
                            autoPlay
                            loop
                            onTimeUpdate={handleVideoTimeUpdate}
                            key={activeVideoUrl}
                            src={activeVideoUrl}
                            className="w-full h-full object-contain"
                          />
                        ) : (
                          <div className="text-center p-6 text-slate-400 text-xs flex flex-col items-center gap-2">
                            <Loader2 size={20} className="animate-spin text-[var(--mu)]" />
                            <span>Assembling 16:9 video stream...</span>
                          </div>
                        )}
                      </div>
                    </div>
                  ) : (
                    <div className="relative w-full max-w-[324px] mx-auto aspect-[9/16] rounded-md p-1 bg-[var(--slab)] border border-[var(--ln)] flex items-center justify-center overflow-hidden">
                      <div className="relative w-full h-full rounded overflow-hidden bg-black flex items-center justify-center">
                        {activeVideoUrl ? (
                          <video
                            ref={videoRef}
                            controls
                            playsInline
                            autoPlay
                            loop
                            onTimeUpdate={handleVideoTimeUpdate}
                            key={activeVideoUrl}
                            src={activeVideoUrl}
                            className="w-full h-full object-cover"
                          />
                        ) : (
                          <div className="text-center p-6 text-slate-400 text-xs flex flex-col items-center gap-2">
                            <Loader2 size={20} className="animate-spin text-[var(--mu)]" />
                            <span>Assembling 9:16 video stream...</span>
                          </div>
                        )}

                        <SafeZoneOverlay
                          visible={showSafeZone}
                          platform={safeZonePlatform}
                          caption={jobMeta.script?.hook || `The breakdown of ${job.niche}`}
                        />
                      </div>
                    </div>
                  )}

                  {/* Transport keyboard shortcut hints */}
                  <div className="flex items-center justify-between text-[11px] text-[var(--faint)] pt-0.5">
                    <span className="inline-flex items-center gap-1">
                      <kbd className="px-1.5 py-0.5 rounded bg-[var(--gl2)] border border-[var(--ln)] font-mono">Space</kbd>
                      <span>play / pause</span>
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <kbd className="px-1 py-0.5 rounded bg-[var(--gl2)] border border-[var(--ln)] font-mono">&larr;</kbd>
                      <kbd className="px-1 py-0.5 rounded bg-[var(--gl2)] border border-[var(--ln)] font-mono">&rarr;</kbd>
                      <span>step beat</span>
                    </span>
                  </div>

                  {/* Beat Strip */}
                  {displayScenes.length > 0 && (
                    <div className="pt-2 border-t border-[var(--ln-subtle)] space-y-2">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-medium text-[var(--tx)]">Beat strip</span>
                        <Meta
                          className="text-xs text-[var(--mu)]"
                          items={[
                            <span className="font-mono">{displayScenes.length} beats</span>,
                            beatTimings[selectedBeatIdx] && (
                              <span className="timecode text-[var(--tx)]">
                                #{selectedBeatIdx + 1} {formatTimecode(beatTimings[selectedBeatIdx].start)}
                              </span>
                            )
                          ]}
                        />
                      </div>
                      <div
                        className="flex items-stretch gap-1.5 overflow-x-auto pb-1"
                        role="list"
                        aria-label="Timeline beat strip"
                      >
                        {displayScenes.map((sc: any, bIdx: number) => {
                          const isActive = selectedBeatIdx === bIdx;
                          const timing = beatTimings[bIdx];
                          const cleanPath = sc.image_path
                            ? sc.image_path.replace(/\\/g, '/').replace(/^\/+/, '')
                            : '';
                          const miniThumb = cleanPath ? `/${cleanPath}` : null;

                          return (
                            <button
                              key={bIdx}
                              type="button"
                              onClick={() => seekToBeat(bIdx)}
                              title={`Beat ${bIdx + 1}, ${timing ? formatTimecode(timing.start) : ''}`}
                              className={`w-16 shrink-0 rounded-md border p-1 text-left transition-colors cursor-pointer flex flex-col justify-between gap-1 ${
                                isActive
                                  ? 'border-[var(--ac)] bg-[var(--ac-soft)] text-[var(--tx)]'
                                  : 'border-[var(--ln)] bg-[var(--gl2)] text-[var(--mu)] hover:text-[var(--tx)]'
                              }`}
                            >
                              <div className="w-full h-9 rounded-sm bg-[var(--slab)] overflow-hidden relative flex items-center justify-center">
                                {miniThumb ? (
                                  <img
                                    src={miniThumb}
                                    alt={`Beat ${bIdx + 1}`}
                                    className="w-full h-full object-cover"
                                    onError={(e) => {
                                      (e.target as HTMLElement).style.display = 'none';
                                    }}
                                  />
                                ) : (
                                  <span className="font-mono text-[11px] text-[var(--faint)]">
                                    #{bIdx + 1}
                                  </span>
                                )}
                              </div>
                              <div className="flex items-center justify-between gap-0.5 text-[11px] leading-none">
                                <span className="font-mono font-medium">#{bIdx + 1}</span>
                                <span className="timecode text-[11px] truncate">
                                  {timing ? formatTimecode(timing.start) : '--'}
                                </span>
                              </div>
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </div>

                {/* Automated MP4 QA & Sound Audit Card */}
                <div className="w-full glass-panel p-3.5 space-y-2 text-xs">
                  <div className="flex items-center justify-between font-medium text-[var(--tx)]">
                    <span className="flex items-center gap-2">
                      <span
                        className="tally"
                        data-state={openFreezeCount === 0 ? 'ok' : 'warn'}
                        aria-hidden="true"
                      />
                      <span>Picture and loudness check</span>
                    </span>
                    <span className="timecode text-[var(--tx)]">{lufsVal}</span>
                  </div>
                  <div className="grid grid-cols-2 gap-1.5 text-xs">
                    <div className="glass-subcard px-2.5 py-1.5 flex items-center justify-between">
                      <span className="text-[var(--mu)]">Frozen shots left</span>
                      <span
                        className={`font-mono font-medium ${
                          openFreezeCount === 0 ? 'text-[var(--ok)]' : 'text-[var(--wa)]'
                        }`}
                      >
                        {openFreezeCount}
                      </span>
                    </div>
                    <div className="glass-subcard px-2.5 py-1.5 flex items-center justify-between">
                      <span className="text-[var(--mu)]">Pause before climax</span>
                      <span className="timecode font-medium text-[var(--tx)]">0.40s</span>
                    </div>
                  </div>
                  {selfHealedCount > 0 && (
                    <div className="text-xs text-[var(--mu)] flex items-center gap-2">
                      <span className="tally" data-state="ok" aria-hidden="true" />
                      <span>Fixed {plural(selfHealedCount, 'frozen shot', 'frozen shots')} automatically</span>
                    </div>
                  )}
                </div>

                {/* Delivery check: what is actually inside the encoded MP4 */}
                <div className="w-full glass-panel p-3.5 space-y-2 text-xs">
                  <div className="flex items-center gap-2 font-medium text-[var(--tx)]">
                    <span
                      className="tally"
                      data-state={!deliveryCheck ? 'live' : deliveryCheck.ok ? 'ok' : 'warn'}
                      aria-hidden="true"
                    />
                    <span>Delivery check</span>
                  </div>
                  {deliveryCheck ? (
                    <ul className="space-y-1.5">
                      {Object.entries(deliveryCheck.items).map(([key, item]) => (
                        <li key={key} className="flex items-start justify-between gap-3">
                          <span className="text-[var(--mu)] shrink-0">{deliveryLabels[key] || key}</span>
                          <span
                            className={`text-right ${
                              item.status === 'pass'
                                ? 'text-[var(--ok)]'
                                : item.status === 'fail'
                                  ? 'text-[var(--er)]'
                                  : 'text-[var(--mu)]'
                            }`}
                          >
                            {item.detail}
                          </span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-[var(--mu)]">Not checked. Videos rendered before this check was added have no result.</p>
                  )}
                </div>
              </>
            );
          })()}
        </div>

        {/* Right Column: Storyboard first, Publishing kit second in clean top-level tabs */}
        <div className="space-y-4 min-w-0">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div className="-mb-4">
              <Tabs
                tabs={['Storyboard & beats', 'Publishing kit']}
                activeTab={workspaceTab}
                onChange={setWorkspaceTab}
                ariaLabel="Review workspace views"
                counts={{
                  'Storyboard & beats': displayScenes.length,
                  'Publishing kit': abTitles.length
                }}
              />
            </div>

            {workspaceTab === 'Storyboard & beats' && (
              <div className="flex items-center gap-2 flex-wrap">
                <label className="cursor-pointer inline-flex items-center justify-center gap-1.5 text-[13px] font-medium h-8 px-3 rounded-md border border-[var(--input-border)] bg-[var(--gl2)] hover:bg-[var(--row-hover)] text-[var(--tx)] transition-colors">
                  {uploadAnchorMutation.isPending ? (
                    <Loader2 size={13} className="animate-spin text-[var(--mu)]" />
                  ) : (
                    <Upload size={13} className="text-[var(--mu)]" />
                  )}
                  <span>{uploadAnchorMutation.isPending ? 'Uploading...' : 'Style anchor'}</span>
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    className="hidden"
                    onChange={async (e) => {
                      const f = e.target.files?.[0];
                      if (f && id) {
                        try {
                          await uploadAnchorMutation.mutateAsync({ jobId: id, file: f });
                          setAnchorUploadMsg('Style anchor attached');
                          setTimeout(() => setAnchorUploadMsg(null), 3000);
                        } catch {
                          setAnchorUploadMsg('Upload failed');
                        }
                      }
                    }}
                  />
                </label>

                <Button
                  type="button"
                  variant="secondary"
                  onClick={handleRegenerateAudio}
                  disabled={audioMutation.isPending}
                >
                  {audioMutation.isPending ? (
                    <Loader2 size={13} className="animate-spin" />
                  ) : (
                    <Mic size={13} />
                  )}
                  <span>
                    {audioMutation.isPending
                      ? 'Syncing...'
                      : hasUnsavedEdits
                      ? 'Save & re-sync voiceover'
                      : 'Regenerate voiceover'}
                  </span>
                </Button>
              </div>
            )}
          </div>

          {/* Tab 1: Storyboard & beats */}
          <div role="tabpanel" aria-label="Storyboard & beats" hidden={workspaceTab !== 'Storyboard & beats'}>
            {workspaceTab === 'Storyboard & beats' && (
              <div className="space-y-4">
                {hasUnsavedEdits && (
                  <div className="glass-panel px-4 py-2.5 border-[var(--ac)] flex items-center justify-between gap-3 flex-wrap text-[13px]">
                    <span className="flex items-center gap-2 text-[var(--tx)]">
                      <span className="tally" data-state="warn" aria-hidden="true" />
                      <span>You have unsaved line or timing edits. Re-sync audio and captions to update the MP4.</span>
                    </span>
                    <div className="flex items-center gap-2">
                      <Button type="button" variant="ghost" onClick={handleDiscardEdits}>
                        Discard
                      </Button>
                      <Button
                        type="button"
                        variant="primary"
                        onClick={handleRegenerateAudio}
                        disabled={audioMutation.isPending}
                      >
                        {audioMutation.isPending ? 'Syncing...' : 'Save & re-sync'}
                      </Button>
                    </div>
                  </div>
                )}

                {(job?.config?.anchor_url || anchorUploadMsg) && (
                  <div className="glass-panel p-3 flex items-center gap-2.5 text-xs">
                    {job?.config?.anchor_url && (
                      <img
                        src={job.config.anchor_url}
                        alt="Style anchor"
                        className="w-8 h-8 rounded object-cover border border-[var(--ln)]"
                      />
                    )}
                    <div>
                      <span className="font-medium text-[var(--tx)]">Style reference: </span>
                      <span className="text-[var(--mu)]">
                        {anchorUploadMsg || 'Reference image attached to guide visuals'}
                      </span>
                    </div>
                  </div>
                )}

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {displayScenes.map((sc: any, idx: number) => {
                    const isRerolling = activeRerollingIndex === idx;
                    const isActiveBeat = selectedBeatIdx === idx;
                    const timing = beatTimings[idx];
                    const cleanImgPath = sc.image_path
                      ? sc.image_path.replace(/\\/g, '/').replace(/^\/+/, '')
                      : '';
                    const thumbUrl = cleanImgPath ? `/${cleanImgPath}` : null;
                    const foleyTag = sc.sound_design?.foley_sfx || null;
                    const hasAudioCut = Boolean(sc.is_climax_entry || sc.sound_design?.audio_cut_before_sec > 0);
                    const rawBadge = sc.badge ? String(sc.badge) : '';
                    const displayBadge = rawBadge
                      ? rawBadge === rawBadge.toUpperCase() && rawBadge.length > 3
                        ? rawBadge.charAt(0) + rawBadge.slice(1).toLowerCase()
                        : rawBadge
                      : `Beat ${idx + 1}`;

                    return (
                      <Card
                        key={idx}
                        onFocusCapture={() => setSelectedBeatIdx(idx)}
                        onClick={(e: any) => {
                          const tag = (e.target as HTMLElement)?.tagName;
                          if (tag !== 'TEXTAREA' && tag !== 'INPUT' && tag !== 'BUTTON' && tag !== 'A' && tag !== 'LABEL') {
                            seekToBeat(idx);
                          }
                        }}
                        className={`!p-4 flex flex-col justify-between space-y-3 transition-colors ${
                          isActiveBeat ? '!border-[var(--ac)]' : ''
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2 flex-wrap">
                          <button
                            type="button"
                            onClick={() => seekToBeat(idx)}
                            title="Seek monitor to this beat"
                            className="flex items-center gap-2 min-w-0 text-left cursor-pointer"
                          >
                            <span
                              className={`w-6 h-6 rounded font-mono font-medium text-xs flex items-center justify-center shrink-0 transition-colors ${
                                isActiveBeat
                                  ? 'bg-[var(--ac)] text-white'
                                  : 'bg-[var(--gl2)] text-[var(--mu)]'
                              }`}
                            >
                              {idx + 1}
                            </span>
                            <span className="text-[13px] font-medium text-[var(--tx)] truncate">
                              {displayBadge}
                            </span>
                            {timing && (
                              <span className="timecode text-xs text-[var(--mu)] shrink-0">
                                {formatTimecode(timing.start)}-{formatTimecode(timing.end)}
                              </span>
                            )}
                          </button>
                          <div className="flex items-center gap-1.5">
                            {hasAudioCut && <Badge variant="warning">0.4s audio cut</Badge>}
                            {foleyTag && (
                              <span className="text-[11px] font-mono text-[var(--mu)] bg-[var(--gl2)] px-1.5 py-0.5 rounded inline-flex items-center gap-1">
                                <Volume2 size={11} />
                                <span>{String(foleyTag).replace('.wav', '')}</span>
                              </span>
                            )}
                            <div className="inline-flex items-center rounded bg-[var(--gl2)] border border-[var(--ln)] text-[11px] timecode">
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  handleSceneDurationDelta(idx, -0.2);
                                }}
                                aria-label={`Shorten beat ${idx + 1} by 0.2s`}
                                className="w-5 h-6 grid place-items-center text-[var(--mu)] hover:text-[var(--tx)] cursor-pointer"
                              >
                                <Minus size={10} />
                              </button>
                              <span className="px-1 text-[var(--tx)]">
                                {(Number(sc.duration) || 3.0).toFixed(1)}s
                              </span>
                              <button
                                type="button"
                                onClick={(e) => {
                                  e.stopPropagation();
                                  handleSceneDurationDelta(idx, 0.2);
                                }}
                                aria-label={`Extend beat ${idx + 1} by 0.2s`}
                                className="w-5 h-6 grid place-items-center text-[var(--mu)] hover:text-[var(--tx)] cursor-pointer"
                              >
                                <Plus size={10} />
                              </button>
                            </div>
                          </div>
                        </div>

                        <div className="flex gap-3">
                          <button
                            type="button"
                            onClick={() => seekToBeat(idx)}
                            title="Seek monitor to this beat"
                            className="relative w-24 h-36 rounded-md bg-[var(--slab)] border border-[var(--ln)] overflow-hidden shrink-0 flex items-center justify-center cursor-pointer"
                          >
                            {sc.video_path && (
                              <span className="absolute top-1 right-1 z-10 bg-black/75 text-white preserve-white font-medium text-[11px] px-1.5 py-0.5 rounded">
                                Video
                              </span>
                            )}
                            {thumbUrl ? (
                              <img
                                src={thumbUrl}
                                alt={`Beat ${idx + 1}`}
                                className="w-full h-full object-cover"
                                onError={(e) => {
                                  (e.target as HTMLElement).style.display = 'none';
                                }}
                              />
                            ) : (
                              <div className="text-[11px] text-[var(--mu)] font-mono text-center p-1">
                                Plate
                              </div>
                            )}
                            {(isRerolling || activeUploadingIndex === idx) && (
                              <div className="absolute inset-0 bg-black/75 flex flex-col items-center justify-center gap-1 text-[11px] text-white preserve-white z-20">
                                <Loader2 size={16} className="animate-spin" />
                                <span>{activeUploadingIndex === idx ? 'Stitching...' : 'Re-rolling...'}</span>
                              </div>
                            )}
                          </button>

                          <div className="flex-1 flex flex-col justify-between space-y-2 text-xs min-w-0">
                            <div className="space-y-1">
                              <label className="text-xs font-medium text-[var(--mu)]">
                                Spoken voiceover
                              </label>
                              <textarea
                                rows={2}
                                value={sc.text || ''}
                                onChange={(e) => handleSceneTextChange(idx, e.target.value)}
                                className="glass-input w-full p-2 text-[13px] resize-none"
                                placeholder="Spoken narration for this beat..."
                              />
                            </div>

                            <div className="space-y-1">
                              <label className="text-xs font-medium text-[var(--mu)]">
                                Visual prompt
                              </label>
                              <textarea
                                rows={2}
                                value={sc.prompt || `${sc.text}, ${stylePreset}`}
                                onChange={(e) => handleScenePromptChange(idx, e.target.value)}
                                className="glass-input w-full p-2 text-xs leading-relaxed resize-none"
                                placeholder="Visual prompt for this beat..."
                              />
                            </div>

                            {!['motion_card', 'declassified_scan', 'evidence_board', 'map_flyover'].includes(sc.beat_type) && (
                              <div className="space-y-1">
                                <label
                                  htmlFor={`photo-search-${idx}`}
                                  className="text-xs font-medium text-[var(--mu)]"
                                >
                                  Photo search
                                </label>
                                <input
                                  id={`photo-search-${idx}`}
                                  type="text"
                                  value={sc.search_query || ''}
                                  onChange={(e) => handleSceneSearchChange(idx, e.target.value)}
                                  className="glass-input w-full h-8 px-2 text-xs"
                                  placeholder="e.g. Glomar Explorer 1974"
                                  aria-describedby={`photo-search-help-${idx}`}
                                />
                                <p id={`photo-search-help-${idx}`} className="text-[11px] text-[var(--mu)]">
                                  Names, places or years. Real photos and footage are searched with these words first; re-roll to apply.
                                </p>
                              </div>
                            )}
                          </div>
                        </div>

                        <div className="flex items-center flex-wrap gap-1.5 pt-2.5 border-t border-[var(--ln-subtle)]">
                          <Button
                            type="button"
                            variant="secondary"
                            onClick={() => handleRerollVisual(idx)}
                            disabled={
                              isRerolling ||
                              rerollMutation.isPending ||
                              activeUploadingIndex === idx ||
                              activeAiVideoIndex === idx
                            }
                            className="!h-7 !px-2.5 !text-xs"
                          >
                            <RotateCw
                              size={12}
                              className={
                                isRerolling
                                  ? 'animate-spin text-[var(--mu)]'
                                  : 'text-[var(--mu)]'
                              }
                            />
                            <span>{isRerolling ? 'Stitching...' : 'Re-roll'}</span>
                          </Button>


                          <label
                            className="inline-flex items-center justify-center gap-1.5 text-xs font-medium h-7 px-2.5 rounded-md border border-[var(--input-border)] bg-[var(--gl2)] hover:bg-[var(--row-hover)] text-[var(--tx)] transition-colors cursor-pointer"
                            title="Upload custom video clip (.mp4, .mov) or image"
                          >
                            <input
                              type="file"
                              accept="video/mp4,video/quicktime,video/webm,image/png,image/jpeg,image/webp"
                              className="hidden"
                              disabled={activeUploadingIndex === idx}
                              onChange={(e) => handleUploadCustomMedia(idx, e)}
                            />
                            {activeUploadingIndex === idx ? (
                              <Loader2 size={12} className="animate-spin text-[var(--mu)]" />
                            ) : (
                              <Upload size={12} className="text-[var(--mu)]" />
                            )}
                            <span>Replace clip</span>
                          </label>
                          <ActionMenu
                            label={`More actions for beat ${idx + 1}`}
                            align="start"
                            trigger={<MoreHorizontal size={13} />}
                            triggerClassName="grid place-items-center w-7 h-7 rounded-md border border-[var(--input-border)] bg-[var(--gl2)] text-[var(--mu)] hover:text-[var(--tx)] aria-expanded:text-[var(--tx)] cursor-pointer transition-colors"
                            items={[
                              {
                                label: activeAiVideoIndex === idx ? 'Generating…' : 'Make an AI video clip',
                                icon:
                                  activeAiVideoIndex === idx ? (
                                    <Loader2 size={14} className="animate-spin" />
                                  ) : (
                                    <Clapperboard size={14} />
                                  ),
                                disabled:
                                  activeAiVideoIndex === idx || isRerolling || activeUploadingIndex === idx,
                                onSelect: () => handleGenerateBeatAiVideo(idx)
                              },
                              {
                                label: copiedFlowIdx === idx ? 'Copied' : 'Copy prompt for Google Flow',
                                icon: copiedFlowIdx === idx ? <Check size={14} /> : <Copy size={14} />,
                                onSelect: () => {
                                  const fiveBlock =
                                    sc.five_block_prompt ||
                                    formatClientFiveBlockPrompt({
                                      topic: sc.prompt || sc.text || job.niche,
                                      styleId: currentStyleId,
                                      stylePreset,
                                      aspectRatio: job.config?.format || '9:16',
                                      anchorName: sc.image_path
                                    });
                                  navigator.clipboard.writeText(fiveBlock);
                                  setCopiedFlowIdx(idx);
                                  setTimeout(() => setCopiedFlowIdx(null), 2000);
                                }
                              }
                            ]}
                          />
                        </div>

                        {flowHandoffMap[idx] && (
                          <div className="glass-subcard p-2.5 text-xs space-y-1.5">
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-medium text-[var(--tx)] flex items-center gap-1.5">
                                <span className="tally" data-state="warn" aria-hidden="true" />
                                <span>ZeroGPU busy. Use Google Flow handoff:</span>
                              </span>
                              <a
                                href={flowHandoffMap[idx].flow_url || 'https://labs.google/fx/tools/flow'}
                                target="_blank"
                                rel="noreferrer"
                                onClick={() => {
                                  navigator.clipboard.writeText(flowHandoffMap[idx].prompt);
                                }}
                                className="px-2.5 py-1 rounded-md bg-[var(--ac)] hover:bg-[var(--ac2)] text-white font-medium text-xs transition-colors"
                              >
                                Copy &amp; open Flow
                              </a>
                            </div>
                            <p className="text-xs text-[var(--mu)]">
                              5-block prompt ready in clipboard. Render the clip in Google Flow and attach it using Replace clip.
                            </p>
                          </div>
                        )}
                      </Card>
                    );
                  })}
                </div>
              </div>
            )}
          </div>

          {/* Tab 2: Publishing kit */}
          <div role="tabpanel" aria-label="Publishing kit" hidden={workspaceTab !== 'Publishing kit'}>
            {workspaceTab === 'Publishing kit' && (
              <Card className="!p-5 space-y-4">
                <div className="flex items-center justify-between flex-wrap gap-2 pb-3 border-b border-[var(--ln-subtle)]">
                  <div>
                    <h2 className="text-[15px] font-medium text-[var(--tx)]">Publishing kit</h2>
                    <p className="text-xs text-[var(--mu)]">
                      Covers, title variants, verified chapters, pinned comment, and upload checklist
                    </p>
                  </div>

                  <div className="flex items-center gap-2">
                    <div className="flex items-center bg-[var(--gl2)] p-0.5 rounded-md border border-[var(--input-border)] text-xs font-mono">
                      <button
                        type="button"
                        onClick={() => setThumbAspect('16:9')}
                        className={`px-2.5 py-1 rounded font-medium transition-colors cursor-pointer ${
                          thumbAspect === '16:9'
                            ? 'seg-on'
                            : 'text-[var(--mu)] hover:text-[var(--tx)]'
                        }`}
                      >
                        16:9
                      </button>
                      <button
                        type="button"
                        onClick={() => setThumbAspect('9:16')}
                        className={`px-2.5 py-1 rounded font-medium transition-colors cursor-pointer ${
                          thumbAspect === '9:16'
                            ? 'seg-on'
                            : 'text-[var(--mu)] hover:text-[var(--tx)]'
                        }`}
                      >
                        9:16
                      </button>
                    </div>

                    <Button
                      type="button"
                      variant="secondary"
                      onClick={() => id && regenerateThumbsMutation.mutate(id)}
                      disabled={regenerateThumbsMutation.isPending || isThumbLoading}
                      title="Re-render all 3 cover variants"
                    >
                      <RotateCw
                        size={13}
                        className={
                          regenerateThumbsMutation.isPending
                            ? 'animate-spin text-[var(--mu)]'
                            : 'text-[var(--mu)]'
                        }
                      />
                      <span>{regenerateThumbsMutation.isPending ? 'Rendering...' : 'Regenerate covers'}</span>
                    </Button>
                  </div>
                </div>

                <div className="-mb-2">
                  <Tabs
                    tabs={['Covers & titles', 'SEO & chapters', 'Pinned comment & checklist']}
                    activeTab={kitTab}
                    onChange={setKitTab}
                    ariaLabel="Publishing kit sections"
                  />
                </div>

                <div role="tabpanel" aria-label="Covers & titles" hidden={kitTab !== 'Covers & titles'}>
                  {kitTab === 'Covers & titles' && (
                    <div className="space-y-4">
                      {thumbnailData?.variants && thumbnailData.variants.length > 0 ? (
                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                          {thumbnailData.variants.map((v: any, vIdx: number) => {
                            const imgUrl = thumbAspect === '16:9' ? v.thumb_16x9 : v.thumb_9x16;
                            const aspectClass =
                              thumbAspect === '16:9'
                                ? 'aspect-video'
                                : 'aspect-[9/16] max-h-[220px] mx-auto';
                            const posterCopy = pubKit?.thumbnail_concepts?.[vIdx]?.poster_copy;

                            return (
                              <div
                                key={v.id}
                                className="glass-subcard p-2.5 flex flex-col justify-between space-y-2"
                              >
                                <div>
                                  <div className="flex items-center justify-between gap-2 mb-1.5">
                                    <Meta
                                      className="text-xs font-medium text-[var(--tx)] truncate"
                                      items={[
                                        <span className="font-mono text-[var(--mu)]">#{v.id}</span>,
                                        v.name
                                      ]}
                                    />
                                    <span className="text-[11px] font-mono px-1.5 py-0.5 rounded bg-[var(--input-bg)] text-[var(--mu)]">
                                      {posterCopy || thumbAspect}
                                    </span>
                                  </div>

                                  <div
                                    className={`relative rounded-md overflow-hidden bg-[var(--slab)] ${aspectClass} flex items-center justify-center`}
                                  >
                                    <img
                                      src={imgUrl}
                                      alt={v.name}
                                      className="w-full h-full object-cover transition-opacity duration-150"
                                      onError={(e) => {
                                        (e.target as HTMLImageElement).style.display = 'none';
                                      }}
                                    />
                                  </div>

                                  <p
                                    className="text-xs text-[var(--mu)] mt-1.5 line-clamp-1"
                                    title={v.style}
                                  >
                                    {v.style}
                                  </p>
                                </div>

                                <a
                                  href={imgUrl}
                                  download={`thumb_job${id}_v${v.id}_${thumbAspect.replace(':', 'x')}.jpg`}
                                  className="w-full flex items-center justify-center gap-1.5 text-xs font-medium h-8 rounded-md bg-[var(--input-bg)] border border-[var(--input-border)] hover:border-[var(--ac)] text-[var(--tx)] transition-colors"
                                >
                                  <Download size={12} className="text-[var(--mu)]" />
                                  <span>Download {thumbAspect}</span>
                                </a>
                              </div>
                            );
                          })}
                        </div>
                      ) : (
                        <div className="glass-subcard p-5 text-center text-[13px] text-[var(--mu)]">
                          {isThumbLoading
                            ? 'Loading cover variants...'
                            : 'No cover variants rendered yet. Select Regenerate covers to create them.'}
                        </div>
                      )}

                      <div className="glass-subcard p-3.5 space-y-2">
                        <div className="flex items-center justify-between text-[13px] font-medium text-[var(--tx)]">
                          <span>Title variants</span>
                          <span className="text-xs text-[var(--mu)] font-normal">Select to copy</span>
                        </div>

                        <div className="divide-y divide-[var(--ln-subtle)]">
                          {abTitles.map((title: string, tIdx: number) => {
                            const isCopied = copiedTitleIdx === tIdx;
                            return (
                              <div
                                key={tIdx}
                                className="py-2 first:pt-1 last:pb-0 flex items-center justify-between gap-3 text-[13px]"
                              >
                                <span className="text-[var(--tx)] truncate">
                                  <span className="font-mono text-xs text-[var(--mu)] mr-2">
                                    #{tIdx + 1}
                                  </span>
                                  {title}
                                </span>
                                <button
                                  type="button"
                                  onClick={() => {
                                    navigator.clipboard.writeText(title);
                                    setCopiedTitleIdx(tIdx);
                                    setTimeout(() => setCopiedTitleIdx(null), 2000);
                                  }}
                                  className={`px-2.5 h-7 rounded-md text-xs font-medium flex items-center gap-1.5 transition-colors shrink-0 cursor-pointer border ${
                                    isCopied
                                      ? 'border-[var(--ln)] text-[var(--ok)] bg-[var(--input-bg)]'
                                      : 'bg-[var(--input-bg)] border-[var(--input-border)] text-[var(--tx)] hover:border-[var(--ac)]'
                                  }`}
                                >
                                  {isCopied ? <Check size={12} /> : <Copy size={12} className="text-[var(--mu)]" />}
                                  <span>{isCopied ? 'Copied' : 'Copy'}</span>
                                </button>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    </div>
                  )}
                </div>

                <div role="tabpanel" aria-label="SEO & chapters" hidden={kitTab !== 'SEO & chapters'}>
                  {kitTab === 'SEO & chapters' && (
                    <div className="space-y-3">
                      <div className="glass-subcard p-3.5 space-y-2">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[13px] font-medium text-[var(--tx)]">
                            Description &amp; verified chapters
                          </span>
                          <Button
                            type="button"
                            variant="secondary"
                            onClick={() =>
                              copyTextWithKey(
                                'seo',
                                pubKit?.seo_description || `${job.niche}\n\n00:00 Opening hook`
                              )
                            }
                          >
                            {copiedKey === 'seo' ? <Check size={12} className="text-[var(--ok)]" /> : <Copy size={12} className="text-[var(--mu)]" />}
                            <span>{copiedKey === 'seo' ? 'Copied' : 'Copy description'}</span>
                          </Button>
                        </div>
                        <pre className="p-3 rounded-md bg-[var(--input-bg)] text-xs font-mono text-[var(--tx)] whitespace-pre-wrap leading-relaxed max-h-48 overflow-y-auto">
                          {pubKit?.seo_description || 'Generating description and chapters...'}
                        </pre>
                      </div>

                      {pubKit?.chapters && pubKit.chapters.length > 0 && (
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                          {pubKit.chapters.map((ch: any, ci: number) => (
                            <div
                              key={ci}
                              className="glass-subcard px-3 py-2 flex items-center justify-between text-[13px]"
                            >
                              <span className="text-[var(--tx)] truncate">{ch.title}</span>
                              <span className="timecode text-xs text-[var(--mu)] shrink-0 ml-2">
                                {ch.timestamp}
                              </span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>

                <div role="tabpanel" aria-label="Pinned comment & checklist" hidden={kitTab !== 'Pinned comment & checklist'}>
                  {kitTab === 'Pinned comment & checklist' && (
                    <div className="space-y-3">
                      <div className="glass-subcard p-3.5 space-y-2">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[13px] font-medium text-[var(--tx)]">
                            Pinned comment
                          </span>
                          <Button
                            type="button"
                            variant="secondary"
                            onClick={() =>
                              copyTextWithKey('pinned', pubKit?.pinned_comment || '')
                            }
                          >
                            {copiedKey === 'pinned' ? <Check size={12} className="text-[var(--ok)]" /> : <Copy size={12} className="text-[var(--mu)]" />}
                            <span>{copiedKey === 'pinned' ? 'Copied' : 'Copy comment'}</span>
                          </Button>
                        </div>
                        <p className="text-[13px] text-[var(--tx)] leading-relaxed p-2.5 rounded-md bg-[var(--input-bg)]">
                          {pubKit?.pinned_comment ||
                            `Looking at the documented timeline of ${job.niche}, what stands out most to you?`}
                        </p>
                      </div>

                      {pubKit?.checklist && (
                        <div className="glass-subcard p-3.5 space-y-2">
                          <span className="text-[13px] font-medium text-[var(--tx)] block">
                            Pre-publish QA checklist
                          </span>
                          <div className="divide-y divide-[var(--ln-subtle)]">
                            {pubKit.checklist.map((c: any, cIdx: number) => (
                              <div
                                key={cIdx}
                                className="flex items-center justify-between gap-2 text-xs py-1.5 first:pt-0.5 last:pb-0"
                              >
                                <span className="text-[var(--tx)] flex items-center gap-2">
                                  <span
                                    className="tally"
                                    data-state={c.passed ? 'ok' : 'warn'}
                                    aria-hidden="true"
                                  />
                                  <span>{c.item}</span>
                                </span>
                                <span
                                  className={`text-xs ${
                                    c.passed ? 'text-[var(--ok)]' : 'text-[var(--wa)]'
                                  }`}
                                >
                                  {c.passed ? 'Verified' : 'Review'}
                                </span>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </Card>
            )}
          </div>
        {/* Sign-off bar: sticks to the bottom of the storyboard column, beside the preview, never over it */}
        <Card className="!p-4 sticky bottom-4 z-20">
          <div className="flex flex-col sm:flex-row items-center justify-between gap-4">
            <div className="text-[13px] text-[var(--mu)]">
              <Meta
                items={[
                  <span className="text-[var(--tx)] font-medium">Review sign-off</span>,
                  <span className="timecode">{displayScenes.length} beats</span>,
                  <span className="timecode">{totalDuration}</span>
                ]}
              />
            </div>

            <div className="flex items-center flex-wrap gap-2 w-full sm:w-auto justify-end">
              {activeVideoUrl && (
                <a
                  href={activeVideoUrl}
                  download={`${String(job.niche || 'video').replace(/[^a-zA-Z0-9_-]/g, '_')}.mp4`}
                  className="rounded-md font-medium px-3 h-8 text-[13px] transition-colors bg-[var(--gl2)] hover:bg-[var(--row-hover)] border border-[var(--input-border)] text-[var(--tx)] inline-flex items-center justify-center gap-1.5"
                >
                  <Download size={14} className="text-[var(--mu)]" />
                  <span>MP4</span>
                </a>
              )}

              {activeVideoUrl && (
                <a
                  href={`/api/jobs/${id}/export`}
                  className="rounded-md font-medium px-3 h-8 text-[13px] transition-colors bg-[var(--gl2)] hover:bg-[var(--row-hover)] border border-[var(--input-border)] text-[var(--tx)] inline-flex items-center justify-center gap-1.5"
                >
                  <Package size={14} className="text-[var(--mu)]" />
                  <span>Export ZIP</span>
                </a>
              )}

              <Button
                type="button"
                variant={primaryAction === 'pack' ? 'primary' : 'secondary'}
                onClick={handlePublish}
                disabled={isPublishing}
                className="!px-4"
              >
                {isPublishing ? (
                  <Loader2 size={14} className="animate-spin" />
                ) : isPublished || isReadyToPublish ? (
                  <span className="tally" data-state="ok" aria-hidden="true" />
                ) : (
                  <Check size={14} />
                )}
                <span>
                  {isPublishing
                    ? 'Preparing pack...'
                    : isPublished
                    ? 'Published'
                    : isReadyToPublish
                    ? 'Ready to publish'
                    : 'Approve & prepare pack'}
                </span>
              </Button>
            </div>
          </div>
        </Card>
        </div>
      </div>


      <VideoStudioModal isOpen={isStudioOpen} onClose={() => setIsStudioOpen(false)} job={job} />

      <DirectorChatDrawer
        isOpen={isDirectorChatOpen}
        onClose={() => setIsDirectorChatOpen(false)}
        jobId={Number(id)}
        onVideoUpdated={(newUrl) => {
          setOverrideVideoUrl(newUrl);
        }}
      />
    </div>
  );
}
