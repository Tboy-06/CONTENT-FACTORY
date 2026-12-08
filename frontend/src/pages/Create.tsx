import { useState, useRef, useEffect, type MouseEvent } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import {
  ListPlus,
  Loader2,
  ArrowRight,
  AlertCircle,
  Upload,
  X,
  Clapperboard,
  Monitor,
  Smartphone,
  Copy,
  Check,
  Play,
  Square
} from 'lucide-react';
import { Button, Badge, Meta } from '../components/ui';
import {
  useCreateInstantJob,
  useBrainstormHooks,
  useUploadAnchor,
  useVideoGenStatus,
  useVoicePreview,
  api
} from '../api/client';
import {
  UNIFIED_STYLES,
  normalizeStyleId,
  resolveStyleMeta,
  formatClientFiveBlockPrompt
} from '../lib/directorStyles';
import DirectorChatDrawer from '../components/DirectorChatDrawer';

const stylePresets = [
  {
    id: 'Dark Documentary',
    label: 'Dark documentary',
    desc: 'Anamorphic shadows, cold cobalt contrast, 35mm grain',
    swatch: 'from-slate-950 via-blue-950 to-slate-900 border-sky-400/40',
    monitorBg:
      'radial-gradient(120% 90% at 80% 15%, rgba(56,189,248,0.28) 0%, transparent 55%), linear-gradient(160deg, #050b16 0%, #0f1f38 55%, #070d19 100%)'
  },
  {
    id: 'Vintage 35mm',
    label: 'Vintage 35mm',
    desc: 'Warm Kodak Portra halation, archival amber highlights',
    swatch: 'from-stone-900 via-amber-900 to-stone-950 border-amber-400/45',
    monitorBg:
      'radial-gradient(110% 90% at 80% 20%, rgba(251,191,36,0.32) 0%, transparent 58%), linear-gradient(160deg, #1c140d 0%, #422611 55%, #17110b 100%)'
  },
  {
    id: 'Cyberpunk Neo-Noir',
    label: 'Teal split noir',
    desc: 'Cyan rim lighting, deep obsidian blacks',
    swatch: 'from-slate-950 via-teal-900 to-cyan-950 border-teal-400/45',
    monitorBg:
      'radial-gradient(115% 90% at 85% 15%, rgba(20,184,166,0.35) 0%, transparent 58%), linear-gradient(160deg, #04131a 0%, #0d3b46 55%, #051017 100%)'
  },
  {
    id: 'Minimalist Studio',
    label: 'Clean editorial',
    desc: 'Neutral studio key light, crisp daylight contrast',
    swatch: 'from-slate-700 via-slate-600 to-slate-800 border-slate-300/50',
    monitorBg:
      'radial-gradient(120% 90% at 75% 15%, rgba(226,232,240,0.28) 0%, transparent 60%), linear-gradient(160deg, #1e293b 0%, #334155 55%, #0f172a 100%)'
  }
];

const voices = [
  {
    id: 'en-US-AndrewMultilingualNeural',
    shortLabel: 'Andrew Multilingual',
    badge: 'Trailer male',
    desc: 'Warm broadcast narrator'
  },
  {
    id: 'en-US-AvaMultilingualNeural',
    shortLabel: 'Ava Multilingual',
    badge: 'Doc female',
    desc: 'Investigative storyteller'
  },
  {
    id: 'en-US-BrianMultilingualNeural',
    shortLabel: 'Brian Multilingual',
    badge: 'Editorial male',
    desc: 'High-tempo explainer delivery'
  },
  {
    id: 'am_michael',
    shortLabel: 'Kokoro-82M Michael',
    badge: 'Offline CPU',
    desc: 'Local int8 ONNX weights'
  }
];

const durations = [
  { id: '45s', label: '45s', sub: 'Fast short', seconds: 45 },
  { id: '60s', label: '60s', sub: 'Full short', seconds: 60 },
  { id: '3m', label: '3m', sub: 'Essay', seconds: 180 },
  { id: '5m', label: '5m', sub: 'Deep dive', seconds: 300 }
];

const durationTimecodes: Record<string, string> = {
  '45s': '00:00:45:00',
  '60s': '00:01:00:00',
  '3m': '00:03:00:00',
  '5m': '00:05:00:00'
};

const engineModes = [
  { id: 'auto', label: 'Auto (free)', desc: 'Synced playbooks with free cloud and local fallback' },
  { id: 'antigravity_agent', label: 'Director skills', desc: 'Skill playbook routing' },
  { id: 'openrouter_free', label: 'OpenRouter :free', desc: 'Free-tier model catalog only' },
  { id: 'offline_spark', label: 'Local Spark CPU', desc: 'Local GGUF weights on CPU' }
];

const STYLE_CATEGORIES = [
  { id: 'All Styles', label: 'All styles' },
  { id: 'Documentary & Cinema', label: 'Documentary & cinema' },
  { id: 'Explainer & 2D', label: 'Explainer & 2D' },
  { id: 'Stylized & Tech', label: 'Stylized & tech' }
] as const;

const quickStarters = [
  'CIA Project Azorian',
  'The 1971 D.B. Cooper hijacking',
  'How undersea fiber cables work (2D metaphor)',
  'Why planes avoid Tibet'
];

const pipelineSteps = [
  { id: 1, name: 'Script & dossier', stage: 'SCRIPT' },
  { id: 2, name: 'Voiceover & captions', stage: 'AUDIO' },
  { id: 3, name: 'Scene plates', stage: 'PLATES' },
  { id: 4, name: 'Master encode & QC', stage: 'FFMPEG' }
];

function estimateBeatsCount(durationId: string, cpmStr: string, previewSample: boolean): number {
  const durObj = durations.find((d) => d.id === durationId) || durations[0];
  const effectiveSec = previewSample ? Math.min(20, durObj.seconds) : durObj.seconds;
  const nums = (cpmStr.match(/\d+/g) || []).map(Number);
  const avgCpm = nums.length >= 2 ? (nums[0] + nums[1]) / 2 : nums[0] || 24;
  return Math.max(6, Math.round((effectiveSec / 60) * avgCpm));
}

export default function Create() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const topicInputRef = useRef<HTMLInputElement | null>(null);
  const previewAudioRef = useRef<HTMLAudioElement | null>(null);
  // Job-progress poller; stopped when the page unmounts so it never keeps
  // fetching (or redirects you) after you have navigated elsewhere.
  const pollTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const stopPolling = () => {
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  };
  useEffect(() => stopPolling, []);

  const [topic, setTopic] = useState(() => searchParams.get('topic') || '');
  const [scriptMode, setScriptMode] = useState<'ai' | 'custom'>('ai');
  const [customScript, setCustomScript] = useState('');
  const [topicError, setTopicError] = useState<string | null>(null);
  const [topicTouched, setTopicTouched] = useState(false);
  const [styleCategoryFilter, setStyleCategoryFilter] = useState<string>('All Styles');
  const [genre, setGenre] = useState(() => normalizeStyleId(searchParams.get('genre')));

  useEffect(() => {
    const g = searchParams.get('genre');
    if (g) {
      const norm = normalizeStyleId(g);
      setGenre(norm);
      const meta = resolveStyleMeta(norm);
      if (meta.id !== 'auto') {
        setStylePreset(meta.defaultPreset);
      }
    }
    const t = searchParams.get('topic');
    if (t) {
      setTopic(t);
    }
  }, [searchParams]);

  useEffect(() => {
    return () => {
      previewAudioRef.current?.pause();
    };
  }, []);

  const [stylePreset, setStylePreset] = useState('Dark Documentary');
  const [voice, setVoice] = useState('en-US-AndrewMultilingualNeural');
  const [playingVoiceId, setPlayingVoiceId] = useState<string | null>(null);
  const [loadingVoiceId, setLoadingVoiceId] = useState<string | null>(null);
  const [aspectRatio, setAspectRatio] = useState('9:16');
  const [duration, setDuration] = useState('45s');
  const [previewSample, setPreviewSample] = useState(false);
  const [engineMode, setEngineMode] = useState('auto');
  const [anchorFile, setAnchorFile] = useState<File | null>(null);
  const [anchorPreview, setAnchorPreview] = useState<string | null>(null);
  const [isGenerating, setIsGenerating] = useState(false);
  const [activeStepIndex, setActiveStepIndex] = useState(0);
  const [suggestedHooks, setSuggestedHooks] = useState<string[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [isDirectorChatOpen, setIsDirectorChatOpen] = useState(false);
  const [flowCopied, setFlowCopied] = useState(false);

  const { data: videoGenStatus } = useVideoGenStatus();
  const instantMutation = useCreateInstantJob();
  const brainstormMutation = useBrainstormHooks();
  const uploadAnchorMutation = useUploadAnchor();
  const voicePreviewMutation = useVoicePreview();

  const selectedStyleMeta = resolveStyleMeta(genre);
  const selectedStyleObj = stylePresets.find((s) => s.id === stylePreset) || stylePresets[0];
  const selectedVoiceObj = voices.find((v) => v.id === voice) || voices[0];
  const estBeats = estimateBeatsCount(duration, selectedStyleMeta.cpm, previewSample);

  const customWords = customScript.trim() ? customScript.trim().split(/\s+/).length : 0;
  const customEstSeconds = Math.max(5, Math.round((customWords / 155) * 60));

  const visibleUnifiedStyles = UNIFIED_STYLES.filter((s) => {
    if (styleCategoryFilter === 'All Styles') return true;
    return s.category === styleCategoryFilter || s.id === 'auto';
  });

  const handleSelectUnifiedStyle = (nextId: string) => {
    setGenre(nextId);
    const meta = resolveStyleMeta(nextId);
    if (meta.id !== 'auto') {
      setStylePreset(meta.defaultPreset);
    }
  };

  const handleToggleVoicePreview = async (e: MouseEvent, voiceId: string) => {
    e.preventDefault();
    e.stopPropagation();

    if (playingVoiceId === voiceId) {
      previewAudioRef.current?.pause();
      setPlayingVoiceId(null);
      return;
    }

    previewAudioRef.current?.pause();
    setLoadingVoiceId(voiceId);
    try {
      const res = await voicePreviewMutation.mutateAsync(voiceId);
      const audio = new Audio(res.audio_url);
      previewAudioRef.current = audio;
      audio.onended = () => setPlayingVoiceId(null);
      audio.onerror = () => setPlayingVoiceId(null);
      await audio.play();
      setPlayingVoiceId(voiceId);
    } catch (err) {
      console.warn('Voice preview unavailable:', err);
      setPlayingVoiceId(null);
    } finally {
      setLoadingVoiceId(null);
    }
  };

  const handleBrainstorm = async () => {
    const query = topic.trim() || 'Declassified Cold War Operations';
    try {
      const hooks = await brainstormMutation.mutateAsync(query);
      setSuggestedHooks(hooks);
    } catch (e) {
      console.error(e);
    }
  };

  const handleGenerate = async (targetTopic?: string) => {
    if (isGenerating) return;
    const finalTopic = (targetTopic ?? topic).trim();
    if (!finalTopic) {
      setTopicTouched(true);
      setTopicError('Enter a video topic or title before rendering.');
      topicInputRef.current?.focus();
      return;
    }
    if (scriptMode === 'custom' && !customScript.trim()) {
      setTopicError('Paste at least one spoken narration line, or switch back to AI script.');
      return;
    }

    previewAudioRef.current?.pause();
    setPlayingVoiceId(null);
    setTopicError(null);
    setIsGenerating(true);
    setErrorMsg(null);
    setActiveStepIndex(0);

    const stageMap: Record<string, number> = {
      SCRIPT: 0,
      AUDIO: 1,
      PLATES: 2,
      FFMPEG: 3,
      QC1: 4
    };

    try {
      const res = await instantMutation.mutateAsync({
        topic: finalTopic,
        voice,
        style_preset: stylePreset,
        aspect_ratio: aspectRatio,
        duration,
        genre,
        preview_sample: previewSample,
        engine_mode: engineMode,
        custom_script: scriptMode === 'custom' ? customScript.trim() : undefined
      });

      const jobId = res.id;

      if (anchorFile) {
        try {
          await uploadAnchorMutation.mutateAsync({ jobId, file: anchorFile });
        } catch (uploadErr) {
          console.warn('Could not attach visual anchor:', uploadErr);
        }
      }

      const startTime = Date.now();

      stopPolling();
      const interval = setInterval(async () => {
        try {
          const currentJob = await api.get(`/api/jobs/${jobId}`);

          if (currentJob) {
            if (currentJob.current_stage && currentJob.current_stage in stageMap) {
              setActiveStepIndex(stageMap[currentJob.current_stage]);
            }

            const hasVideo = currentJob.assets?.some(
              (a: any) => a.type === 'VIDEO' || a.type === 'video'
            );

            if (
              (currentJob.current_stage === 'QC1' || currentJob.status === 'COMPLETED') &&
              hasVideo
            ) {
              clearInterval(interval);
              setActiveStepIndex(4);
              setTimeout(() => navigate(`/qc1/${jobId}`), 400);
            } else if (currentJob.status === 'FAILED') {
              clearInterval(interval);
              setIsGenerating(false);
              setErrorMsg(
                currentJob.config?.last_error ||
                  (currentJob.current_stage
                    ? `Pipeline failed at stage: ${currentJob.current_stage}`
                    : 'Generation encountered an error. Check Pipeline to retry from checkpoint.')
              );
            }
          }
        } catch {
          // ignore transient poll errors
        }

        if (Date.now() - startTime > 360000) {
          clearInterval(interval);
          setIsGenerating(false);
          setErrorMsg('Render continues in background. Open Pipeline to follow progress.');
        }
      }, 2000);
      pollTimerRef.current = interval;
    } catch (e: any) {
      console.error(e);
      setIsGenerating(false);
      setErrorMsg(e?.message || 'Failed to start video generation.');
    }
  };

  return (
    <div className="min-h-full flex flex-col pb-10 space-y-5">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-base font-medium text-[var(--tx)]">Create</h1>
          <p className="text-[13px] text-[var(--mu)] mt-0.5">
            Configure topic, narration, visual style, and framing
          </p>
        </div>

        <div className="flex items-center gap-2">
          <Button type="button" variant="secondary" onClick={() => navigate('/copilot')}>
            <span>Score a niche</span>
          </Button>
          <Button
            type="button"
            variant="secondary"
            onClick={() => setIsDirectorChatOpen(true)}
            title="Open director drawer to analyze reference videos or slice shorts"
          >
            <Clapperboard size={14} className="text-[var(--mu)]" />
            <span>Director</span>
          </Button>
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        {/* Left column (8/12): creative controls */}
        <form
          id="studio-create-form"
          action="/api/jobs/instant"
          method="POST"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            handleGenerate();
          }}
          className="xl:col-span-8 flex flex-col gap-5 min-w-0"
        >
          {/* Topic & script mode */}
          <div className="glass-panel p-5 space-y-3.5">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <label
                htmlFor="studio-topic-input"
                className="text-[14px] font-medium text-[var(--tx)] flex items-center gap-1.5"
              >
                <span>{scriptMode === 'custom' ? 'Project title' : 'Topic or brief'}</span>
                <span className="text-[var(--er)]" aria-hidden="true">
                  *
                </span>
              </label>

              <div
                role="group"
                aria-label="Script source"
                className="inline-flex items-center p-0.5 rounded-md bg-[var(--gl2)] border border-[var(--ln)] text-xs"
              >
                <button
                  type="button"
                  onClick={() => setScriptMode('ai')}
                  className={`px-2.5 py-1 rounded cursor-pointer transition-colors ${
                    scriptMode === 'ai'
                      ? 'bg-[var(--ac)] text-white font-medium'
                      : 'text-[var(--mu)] hover:text-[var(--tx)]'
                  }`}
                >
                  AI script
                </button>
                <button
                  type="button"
                  onClick={() => setScriptMode('custom')}
                  className={`px-2.5 py-1 rounded cursor-pointer transition-colors ${
                    scriptMode === 'custom'
                      ? 'bg-[var(--ac)] text-white font-medium'
                      : 'text-[var(--mu)] hover:text-[var(--tx)]'
                  }`}
                >
                  Write / paste script
                </button>
              </div>
            </div>

            <div className="flex flex-col sm:flex-row gap-2.5">
              <input
                ref={topicInputRef}
                id="studio-topic-input"
                name="topic"
                type="text"
                required
                enterKeyHint="go"
                aria-invalid={Boolean(topicError)}
                placeholder='e.g. "CIA Project Azorian" or "How submarine fiber cables carry the internet"'
                value={topic}
                onChange={(e) => {
                  setTopic(e.target.value);
                  if (topicError) setTopicError(null);
                }}
                onBlur={() => {
                  setTopicTouched(true);
                  if (topicTouched && !topic.trim()) {
                    setTopicError('Enter a topic or pick one of the starter prompts below.');
                  }
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && scriptMode === 'ai') {
                    e.preventDefault();
                    if (e.nativeEvent.isComposing || (e.nativeEvent as any).keyCode === 229) return;
                    handleGenerate();
                  }
                }}
                disabled={isGenerating}
                className={`glass-input flex-1 px-3.5 py-2 text-sm ${
                  topicError ? '!border-[var(--er)]' : ''
                }`}
              />
              {scriptMode === 'ai' && (
                <Button
                  type="button"
                  variant="secondary"
                  onClick={handleBrainstorm}
                  disabled={brainstormMutation.isPending || isGenerating}
                  className="shrink-0"
                >
                  {brainstormMutation.isPending ? (
                    <Loader2 size={14} className="animate-spin text-[var(--mu)]" />
                  ) : (
                    <ListPlus size={14} className="text-[var(--mu)]" />
                  )}
                  <span>Draft 3 hooks</span>
                </Button>
              )}
            </div>

            {scriptMode === 'custom' && (
              <div className="space-y-1.5 pt-1">
                <div className="flex items-center justify-between text-xs text-[var(--mu)]">
                  <label htmlFor="studio-custom-script">
                    Spoken narration (one sentence or beat per line)
                  </label>
                  <span className="timecode">
                    {customWords > 0
                      ? `${customWords} words (~${customEstSeconds}s)`
                      : '0 words'}
                  </span>
                </div>
                <textarea
                  id="studio-custom-script"
                  rows={5}
                  value={customScript}
                  disabled={isGenerating}
                  onChange={(e) => {
                    setCustomScript(e.target.value);
                    if (topicError) setTopicError(null);
                  }}
                  placeholder={
                    'In 1974, a secret ship sailed into the North Pacific.\nOn paper, Howard Hughes was mining manganese nodules on the ocean floor.\nBelow the hull sat a giant claw built to lift a sunken Soviet submarine.'
                  }
                  className="glass-input w-full p-3 text-[13px] leading-relaxed resize-y"
                />
              </div>
            )}

            {topicError && (
              <div
                id="topic-error-msg"
                role="alert"
                className="text-xs font-medium text-[var(--er)] flex items-center gap-1.5"
              >
                <AlertCircle size={13} className="shrink-0" />
                <span>{topicError}</span>
              </div>
            )}

            {scriptMode === 'ai' && (
              <div className="pill-row-balance items-center gap-1.5 pt-0.5">
                <span className="text-xs text-[var(--mu)] mr-1">Starters</span>
                {quickStarters.map((presetTopic) => (
                  <button
                    key={presetTopic}
                    type="button"
                    disabled={isGenerating}
                    onClick={() => {
                      setTopic(presetTopic);
                      setTopicError(null);
                      if (presetTopic.toLowerCase().includes('2d metaphor')) {
                        handleSelectUnifiedStyle('u4_explainer_2d');
                      }
                    }}
                    className={`px-2.5 py-1 rounded-md text-xs transition-colors cursor-pointer ${
                      topic === presetTopic
                        ? 'bg-[var(--ac)] text-white font-medium'
                        : 'bg-[var(--gl2)] text-[var(--mu)] hover:text-[var(--tx)]'
                    }`}
                  >
                    {presetTopic}
                  </button>
                ))}
              </div>
            )}

            {suggestedHooks.length > 0 && (
              <div className="space-y-2 pt-2.5 border-t border-[var(--ln)]">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-medium text-[var(--tx)]">Suggested hooks</span>
                  <button
                    type="button"
                    onClick={() => setSuggestedHooks([])}
                    className="text-xs text-[var(--mu)] hover:text-[var(--tx)] cursor-pointer"
                  >
                    Dismiss
                  </button>
                </div>
                <div className="grid grid-cols-1 gap-2">
                  {suggestedHooks.map((hook, i) => (
                    <div
                      key={i}
                      className="glass-subcard p-2.5 flex items-center justify-between gap-2 text-[13px]"
                    >
                      <button
                        type="button"
                        disabled={isGenerating}
                        onClick={() => {
                          setTopic(hook);
                          setTopicError(null);
                        }}
                        className="text-left text-[var(--tx)] hover:text-[var(--ac)] flex-1 min-w-0 cursor-pointer transition-colors"
                      >
                        &ldquo;{hook}&rdquo;
                      </button>
                      <button
                        type="button"
                        disabled={isGenerating}
                        onClick={() => {
                          setTopic(hook);
                          handleGenerate(hook);
                        }}
                        className="px-2.5 h-7 rounded-md bg-[var(--ac)] hover:bg-[var(--ac2)] text-white font-medium text-xs flex items-center gap-1 shrink-0 transition-colors cursor-pointer"
                      >
                        <span>Render</span>
                        <ArrowRight size={12} />
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          {/* Style & cut cadence */}
          <fieldset className="glass-panel p-5 border-0 m-0 min-w-0">
            <legend className="text-[14px] font-medium text-[var(--tx)] p-0 mb-2.5">
              Style &amp; cut cadence
            </legend>

            <div className="flex items-center justify-between flex-wrap gap-2 mb-3">
              <div className="pill-row-balance items-center gap-1.5">
                {STYLE_CATEGORIES.map((cat) => {
                  const isCat = styleCategoryFilter === cat.id;
                  return (
                    <button
                      key={cat.id}
                      type="button"
                      onClick={() => setStyleCategoryFilter(cat.id)}
                      className={`px-2.5 py-1 rounded-md text-xs font-medium transition-colors cursor-pointer ${
                        isCat
                          ? 'bg-[var(--ac)] text-white'
                          : 'bg-[var(--gl2)] text-[var(--mu)] hover:text-[var(--tx)]'
                      }`}
                    >
                      {cat.label}
                    </button>
                  );
                })}
              </div>
              <Meta
                className="text-xs font-mono text-[var(--mu)]"
                items={[selectedStyleMeta.shortLabel, selectedStyleMeta.cpm]}
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
              {visibleUnifiedStyles.map((s) => {
                const active = genre === s.id;
                const StyleIcon = s.Icon;
                const inputId = `unified-style-radio-${s.id}`;
                return (
                  <div key={s.id} className="relative">
                    <input
                      id={inputId}
                      type="radio"
                      name="genre"
                      value={s.id}
                      checked={active}
                      disabled={isGenerating}
                      onChange={() => handleSelectUnifiedStyle(s.id)}
                      className="visually-hidden-input"
                    />
                    <label
                      htmlFor={inputId}
                      className={`h-full p-3 rounded-md flex flex-col justify-between gap-1.5 transition-colors cursor-pointer select-none ${
                        active
                          ? 'bg-[var(--ac-soft)] border border-[var(--ac)]'
                          : 'glass-subcard'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2 min-w-0">
                          <StyleIcon
                            size={15}
                            className={active ? 'text-[var(--ac)] shrink-0' : 'text-[var(--mu)] shrink-0'}
                          />
                          <span className="text-[13px] font-medium text-[var(--tx)] truncate">
                            {s.shortLabel}
                          </span>
                        </div>
                        <span className="text-[11px] font-mono text-[var(--mu)] shrink-0">
                          {s.cpm}
                        </span>
                      </div>
                      <p className="text-xs text-[var(--mu)] leading-snug">{s.desc}</p>
                    </label>
                  </div>
                );
              })}
            </div>
          </fieldset>

          {/* Color grade & narrator voice (with 3s preview) */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            <fieldset className="glass-panel p-5 border-0 m-0 min-w-0">
              <legend className="text-[14px] font-medium text-[var(--tx)] p-0 mb-3">
                Color grade (35mm LUT)
              </legend>

              <div className="grid grid-cols-1 gap-2">
                {stylePresets.map((p) => {
                  const active = stylePreset === p.id;
                  const inputId = `style-radio-${p.id.replace(/\s+/g, '-').toLowerCase()}`;
                  return (
                    <div key={p.id} className="relative">
                      <input
                        id={inputId}
                        type="radio"
                        name="style_preset"
                        value={p.id}
                        checked={active}
                        disabled={isGenerating}
                        onChange={() => setStylePreset(p.id)}
                        className="visually-hidden-input"
                      />
                      <label
                        htmlFor={inputId}
                        className={`p-2.5 rounded-md flex items-center gap-3 transition-colors cursor-pointer select-none ${
                          active
                            ? 'bg-[var(--ac-soft)] border border-[var(--ac)]'
                            : 'glass-subcard'
                        }`}
                      >
                        <div
                          className={`w-9 h-9 rounded-md bg-gradient-to-br ${p.swatch} border shrink-0`}
                        />
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-[13px] font-medium text-[var(--tx)] truncate">
                              {p.label}
                            </span>
                            {active && <Check size={14} className="text-[var(--ac)] shrink-0" />}
                          </div>
                          <p className="text-xs text-[var(--mu)] truncate mt-0.5">{p.desc}</p>
                        </div>
                      </label>
                    </div>
                  );
                })}
              </div>
            </fieldset>

            <fieldset className="glass-panel p-5 border-0 m-0 min-w-0">
              <legend className="text-[14px] font-medium text-[var(--tx)] p-0 mb-3">
                Narrator voice
              </legend>

              <div className="grid grid-cols-1 gap-2">
                {voices.map((v) => {
                  const active = voice === v.id;
                  const isPlaying = playingVoiceId === v.id;
                  const isLoadingPreview = loadingVoiceId === v.id;
                  const inputId = `voice-radio-${v.id}`;
                  return (
                    <div key={v.id} className="relative">
                      <input
                        id={inputId}
                        type="radio"
                        name="voice"
                        value={v.id}
                        checked={active}
                        disabled={isGenerating}
                        onChange={() => setVoice(v.id)}
                        className="visually-hidden-input"
                      />
                      <label
                        htmlFor={inputId}
                        className={`p-2.5 rounded-md flex items-center justify-between gap-2.5 transition-colors cursor-pointer select-none ${
                          active
                            ? 'bg-[var(--ac-soft)] border border-[var(--ac)]'
                            : 'glass-subcard'
                        }`}
                      >
                        <div className="min-w-0">
                          <span className="text-[13px] font-medium text-[var(--tx)] block truncate">
                            {v.shortLabel}
                          </span>
                          <p className="text-xs text-[var(--mu)] truncate mt-0.5">{v.desc}</p>
                        </div>
                        <div className="flex items-center gap-2 shrink-0">
                          <span className="text-[11px] font-mono text-[var(--mu)]">
                            {v.badge}
                          </span>
                          <button
                            type="button"
                            onClick={(e) => handleToggleVoicePreview(e, v.id)}
                            aria-label={isPlaying ? `Stop ${v.shortLabel} sample` : `Play ${v.shortLabel} sample`}
                            title={isPlaying ? 'Stop sample' : 'Preview voice'}
                            className="w-7 h-7 grid place-items-center rounded-md bg-[var(--input-bg)] border border-[var(--input-border)] hover:border-[var(--ac)] text-[var(--tx)] cursor-pointer transition-colors"
                          >
                            {isLoadingPreview ? (
                              <Loader2 size={12} className="animate-spin text-[var(--mu)]" />
                            ) : isPlaying ? (
                              <Square size={11} className="text-[var(--ac)]" />
                            ) : (
                              <Play size={11} className="text-[var(--mu)]" />
                            )}
                          </button>
                        </div>
                      </label>
                    </div>
                  );
                })}
              </div>
            </fieldset>
          </div>

          {/* Framing, duration, sample preview, reference frame & collapsible Advanced */}
          <div className="glass-panel p-5 space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
              <fieldset className="border-0 m-0 p-0 min-w-0">
                <legend className="text-[14px] font-medium text-[var(--tx)] mb-2.5 p-0">
                  Aspect ratio
                </legend>
                <div className="grid grid-cols-2 gap-2">
                  {[
                    {
                      id: '9:16',
                      title: '9:16 vertical',
                      sub: 'Shorts, Reels, TikTok',
                      Icon: Smartphone
                    },
                    {
                      id: '16:9',
                      title: '16:9 widescreen',
                      sub: 'YouTube essay, cinema',
                      Icon: Monitor
                    }
                  ].map((fmt) => {
                    const active = aspectRatio === fmt.id;
                    const FmtIcon = fmt.Icon;
                    const inputId = `ratio-radio-${fmt.id.replace(':', 'x')}`;
                    return (
                      <div key={fmt.id} className="relative">
                        <input
                          id={inputId}
                          type="radio"
                          name="aspect_ratio"
                          value={fmt.id}
                          checked={active}
                          disabled={isGenerating}
                          onChange={() => setAspectRatio(fmt.id)}
                          className="visually-hidden-input"
                        />
                        <label
                          htmlFor={inputId}
                          className={`p-3 rounded-md flex items-center gap-2.5 transition-colors cursor-pointer select-none ${
                            active
                              ? 'bg-[var(--ac-soft)] border border-[var(--ac)] text-[var(--tx)]'
                              : 'glass-subcard'
                          }`}
                        >
                          <FmtIcon
                            size={16}
                            className={active ? 'text-[var(--ac)] shrink-0' : 'text-[var(--mu)] shrink-0'}
                          />
                          <div className="min-w-0">
                            <div className="text-[13px] font-medium truncate">{fmt.title}</div>
                            <div className="text-xs text-[var(--mu)] truncate">{fmt.sub}</div>
                          </div>
                        </label>
                      </div>
                    );
                  })}
                </div>
              </fieldset>

              <fieldset className="border-0 m-0 p-0 min-w-0">
                <legend className="text-[14px] font-medium text-[var(--tx)] mb-2.5 p-0">
                  Duration
                </legend>
                <div className="grid grid-cols-4 gap-2">
                  {durations.map((d) => {
                    const active = duration === d.id;
                    const inputId = `dur-radio-${d.id}`;
                    return (
                      <div key={d.id} className="relative">
                        <input
                          id={inputId}
                          type="radio"
                          name="duration"
                          value={d.id}
                          checked={active}
                          disabled={isGenerating}
                          onChange={() => setDuration(d.id)}
                          className="visually-hidden-input"
                        />
                        <label
                          htmlFor={inputId}
                          className={`py-2.5 px-2 rounded-md flex flex-col items-center justify-center text-center transition-colors cursor-pointer select-none ${
                            active
                              ? 'bg-[var(--ac-soft)] border border-[var(--ac)] text-[var(--tx)]'
                              : 'glass-subcard'
                          }`}
                        >
                          <span className="text-[13px] font-medium font-mono">{d.label}</span>
                          <span className="text-[11px] text-[var(--mu)] truncate">{d.sub}</span>
                        </label>
                      </div>
                    );
                  })}
                </div>
              </fieldset>
            </div>

            <div className="pt-3.5 border-t border-[var(--ln)]">
              <div className="glass-subcard p-3.5 flex items-start justify-between gap-3">
                <input
                  id="preview-sample-checkbox"
                  name="preview_sample"
                  type="checkbox"
                  checked={previewSample}
                  disabled={isGenerating}
                  onChange={(e) => setPreviewSample(e.target.checked)}
                  className="w-4 h-4 mt-0.5 rounded cursor-pointer shrink-0"
                />
                <label
                  htmlFor="preview-sample-checkbox"
                  className="flex-1 min-w-0 cursor-pointer select-none"
                >
                  <span className="text-[13px] font-medium text-[var(--tx)] flex items-center gap-2 flex-wrap">
                    <span>Render 20s sample preview first</span>
                    {(duration === '3m' || duration === '5m') && (
                      <Badge variant="warning">Recommended</Badge>
                    )}
                  </span>
                  <span className="text-xs text-[var(--mu)] block mt-0.5 leading-snug">
                    Encodes the opening 20s first so you can check hook pacing and voice before full {duration} render
                  </span>
                </label>
              </div>
            </div>

            {/* Reference frame upload */}
            <div className="pt-3.5 border-t border-[var(--ln)]">
              <div className="flex items-center justify-between mb-2">
                <span className="text-[13px] font-medium text-[var(--tx)]">
                  Reference frame (optional)
                </span>
                {anchorFile && <Badge variant="success">Attached</Badge>}
              </div>

              {anchorPreview ? (
                <div className="glass-subcard p-2.5 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-3 min-w-0">
                    <img
                      src={anchorPreview}
                      alt="Selected visual reference"
                      className="w-10 h-10 rounded-md object-cover border border-[var(--input-border)] shrink-0"
                    />
                    <div className="min-w-0">
                      <div className="text-[13px] font-medium text-[var(--tx)] truncate">
                        {anchorFile?.name}
                      </div>
                      <Meta
                        className="text-xs text-[var(--mu)]"
                        items={[
                          <span className="font-mono">
                            {anchorFile?.size ? (anchorFile.size / 1024).toFixed(0) : 0} KB
                          </span>,
                          'Guides scene plates and image-to-video'
                        ]}
                      />
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      setAnchorFile(null);
                      setAnchorPreview(null);
                    }}
                    aria-label="Remove reference frame"
                    title="Remove reference frame"
                    className="w-7 h-7 grid place-items-center rounded-md text-[var(--mu)] hover:text-[var(--er)] hover:bg-red-500/10 transition-colors cursor-pointer shrink-0"
                  >
                    <X size={15} />
                  </button>
                </div>
              ) : (
                <label
                  htmlFor="anchor-file-upload"
                  className="cursor-pointer border border-dashed border-[var(--input-border)] hover:border-[var(--ac)] rounded-md p-3 bg-[var(--input-bg)] hover:bg-[var(--gl2)] transition-colors flex items-center justify-center gap-2 text-[var(--mu)] hover:text-[var(--tx)]"
                >
                  <Upload size={14} className="shrink-0" />
                  <span className="text-xs">
                    Attach reference frame (.png, .jpg, .webp) for visual continuity
                  </span>
                  <input
                    id="anchor-file-upload"
                    name="anchor_file"
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    className="visually-hidden-input"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) {
                        setAnchorFile(f);
                        setAnchorPreview(URL.createObjectURL(f));
                      }
                    }}
                  />
                </label>
              )}
            </div>

            {/* Collapsible Advanced routing & external Flow prompt */}
            <details className="pt-3.5 border-t border-[var(--ln)] group">
              <summary className="text-xs font-medium text-[var(--mu)] hover:text-[var(--tx)] cursor-pointer select-none flex items-center justify-between">
                <span>Advanced routing &amp; Google Flow prompt</span>
                <span className="font-mono text-[11px]">
                  {engineModes.find((m) => m.id === engineMode)?.label || 'Auto (free)'}
                </span>
              </summary>

              <div className="pt-3 space-y-3">
                <fieldset className="border-0 m-0 p-0 min-w-0">
                  <legend className="text-xs text-[var(--mu)] mb-1.5 p-0">
                    Inference router override
                  </legend>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5">
                    {engineModes.map((em) => {
                      const active = engineMode === em.id;
                      const id = `create-engine-${em.id}`;
                      return (
                        <div key={em.id} className="relative">
                          <input
                            id={id}
                            type="radio"
                            name="engine_mode"
                            value={em.id}
                            checked={active}
                            disabled={isGenerating}
                            onChange={() => setEngineMode(em.id)}
                            className="visually-hidden-input"
                          />
                          <label
                            htmlFor={id}
                            title={em.desc}
                            className={`px-2.5 py-1.5 rounded-md text-xs font-medium block text-center truncate cursor-pointer transition-colors ${
                              active
                                ? 'bg-[var(--ac-soft)] border border-[var(--ac)] text-[var(--tx)]'
                                : 'glass-subcard'
                            }`}
                          >
                            {em.label}
                          </label>
                        </div>
                      );
                    })}
                  </div>
                </fieldset>

                <div className="flex items-center justify-between gap-3 flex-wrap pt-2 border-t border-[var(--ln-subtle)]">
                  <Meta
                    className="text-xs text-[var(--mu)]"
                    items={[
                      `ZeroGPU: ${videoGenStatus?.primary_space || 'Lightricks/LTX-2.5'}`,
                      '5-block shot continuity'
                    ]}
                  />
                  <Button
                    type="button"
                    variant="secondary"
                    onClick={() => {
                      const promptText = formatClientFiveBlockPrompt({
                        topic,
                        styleId: genre,
                        stylePreset,
                        aspectRatio,
                        anchorName: anchorFile?.name
                      });
                      navigator.clipboard.writeText(promptText);
                      setFlowCopied(true);
                      setTimeout(() => setFlowCopied(false), 2500);
                    }}
                  >
                    {flowCopied ? (
                      <Check size={13} className="text-[var(--ok)]" />
                    ) : (
                      <Copy size={13} className="text-[var(--mu)]" />
                    )}
                    <span>{flowCopied ? 'Copied 5-block prompt' : 'Copy 5-block Flow prompt'}</span>
                  </Button>
                </div>
              </div>
            </details>
          </div>
        </form>

        {/* Right column (4/12): sticky broadcast frame monitor & primary render CTA */}
        <div className="xl:col-span-4 flex flex-col gap-5 xl:sticky xl:top-4 min-w-0 preview-deck-container">
          <div className="prismatic-launch-card p-5 studio-monitor-card">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span
                  className="tally"
                  data-state={isGenerating ? 'live' : 'ok'}
                  aria-hidden="true"
                />
                <span className="text-[13px] font-medium text-[#ececea]">Frame monitor</span>
              </div>
              <Meta
                className="timecode text-xs text-[#c2c2bf]"
                items={[
                  aspectRatio === '16:9' ? '1920×1080' : '1080×1920',
                  previewSample
                    ? `00:00:20:00 / ${durationTimecodes[duration] || '00:00:45:00'}`
                    : durationTimecodes[duration] || '00:00:45:00'
                ]}
              />
            </div>

            <div className="py-1 flex items-center justify-center">
              <div
                style={{ background: selectedStyleObj.monitorBg }}
                className={`relative overflow-hidden rounded-lg border border-white/15 flex flex-col justify-between p-3.5 transition-colors ${
                  aspectRatio === '16:9' ? 'w-full aspect-video' : 'w-[196px] aspect-[9/16]'
                }`}
              >
                {anchorPreview && (
                  <img
                    src={anchorPreview}
                    alt=""
                    className="absolute inset-0 w-full h-full object-cover opacity-55 mix-blend-luminosity"
                  />
                )}

                {selectedStyleMeta.anamorphic && (
                  <>
                    <div className="absolute inset-x-0 top-0 h-3.5 bg-black/90 z-10" />
                    <div className="absolute inset-x-0 bottom-0 h-3.5 bg-black/90 z-10" />
                  </>
                )}

                <div className="relative z-20 flex items-center justify-between gap-1.5 text-[11px] timecode text-[#dcdcd9]">
                  <span className="px-1.5 py-0.5 rounded bg-black/65 border border-white/10">
                    <Meta items={[selectedStyleMeta.code, selectedStyleMeta.shortLabel]} />
                  </span>
                  <span className="px-1.5 py-0.5 rounded bg-black/65 border border-white/10">
                    {selectedStyleMeta.cpm}
                  </span>
                </div>

                <div className="relative z-20 my-auto text-center px-1">
                  <span className="inline-block px-2 py-0.5 rounded bg-black/50 border border-white/15 text-[11px] font-mono text-[#dcdcd9] mb-1.5">
                    {selectedStyleObj.label}
                  </span>
                  <p className="text-xs font-medium text-white leading-snug line-clamp-3">
                    {topic.trim() || 'Enter a topic to preview framing'}
                  </p>
                </div>

                <div className="relative z-20 flex flex-col items-center gap-1 pb-1">
                  <div className="px-2.5 py-1 rounded bg-black/80 border border-white/15 text-[11px] font-medium text-[#ececea] text-center">
                    Single-line caption zone
                  </div>
                </div>
              </div>
            </div>

            {/* Live dynamic spec summary */}
            <div className="studio-monitor-meta grid grid-cols-1 gap-2 text-xs pt-1">
              <div className="px-3 py-2 rounded-md bg-white/[0.04] flex items-center justify-between gap-2">
                <span className="text-[#9a9b9f]">Narrator</span>
                <span className="font-medium text-[#ececea] truncate">
                  {selectedVoiceObj.shortLabel.replace(' Multilingual', '')}
                </span>
              </div>
              <div className="px-3 py-2 rounded-md bg-white/[0.04] flex items-center justify-between gap-2">
                <span className="text-[#9a9b9f]">Estimated cuts</span>
                <span className="timecode font-medium text-[#ececea]">
                  ~{estBeats} beats
                </span>
              </div>
            </div>

            <button
              type="submit"
              form="studio-create-form"
              disabled={isGenerating}
              className="w-full h-10 px-4 rounded-md bg-[var(--ac)] hover:bg-[var(--ac2)] disabled:opacity-50 text-white font-medium text-[13px] flex items-center justify-center gap-2 transition-colors cursor-pointer"
            >
              {isGenerating && <Loader2 size={15} className="animate-spin" />}
              <span>
                {isGenerating
                  ? 'Rendering video...'
                  : previewSample
                  ? `Render 20s sample (${aspectRatio})`
                  : `Render ${selectedStyleMeta.code} ${aspectRatio} (${duration})`}
              </span>
            </button>

            {isGenerating && (
              <div className="pt-3 border-t border-white/10 space-y-2.5" aria-live="polite">
                <div className="flex items-center justify-between text-xs text-[#dcdcd9]">
                  <span>Render progress</span>
                  <span className="timecode text-[#9a9b9f]">
                    Stage {Math.min(activeStepIndex + 1, 4)} / 4
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  {pipelineSteps.map((step, idx) => {
                    const isPast = idx < activeStepIndex;
                    const isCurrent = idx === activeStepIndex;
                    return (
                      <div
                        key={step.id}
                        aria-current={isCurrent ? 'step' : undefined}
                        className={`p-2.5 rounded-md text-xs flex flex-col justify-between gap-1 ${
                          isCurrent
                            ? 'bg-white/[0.08] text-white'
                            : isPast
                            ? 'bg-white/[0.04] text-[#dcdcd9]'
                            : 'bg-white/[0.03] text-[#9a9b9f]'
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <span className="timecode text-[11px] text-[#9a9b9f]">
                            {step.id}/4
                          </span>
                          <span
                            className="tally"
                            data-state={isPast ? 'ok' : isCurrent ? 'live' : undefined}
                            aria-hidden="true"
                          />
                        </div>
                        <span className="font-medium leading-tight">{step.name}</span>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {errorMsg && (
              <div
                role="alert"
                className="p-3 bg-red-500/15 border border-red-500/40 rounded-md flex items-center justify-between gap-2 text-xs text-red-100"
              >
                <div className="flex items-center gap-2 min-w-0">
                  <AlertCircle size={14} className="text-red-300 shrink-0" />
                  <span className="font-medium">{errorMsg}</span>
                </div>
                <button
                  type="button"
                  onClick={() => setErrorMsg(null)}
                  className="w-7 h-7 grid place-items-center rounded-md text-red-200 hover:text-white cursor-pointer shrink-0"
                  aria-label="Dismiss error"
                >
                  <X size={14} />
                </button>
              </div>
            )}
          </div>
        </div>
      </div>

      <DirectorChatDrawer isOpen={isDirectorChatOpen} onClose={() => setIsDirectorChatOpen(false)} />
    </div>
  );
}
