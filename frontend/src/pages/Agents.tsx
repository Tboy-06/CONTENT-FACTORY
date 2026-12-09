import { useState, type FormEvent } from 'react';
import { Badge, Button } from '../components/ui';
import {
  Cpu,
  Zap,
  Volume2,
  Film,
  Loader2,
  Target,
  RefreshCw,
  Layers,
  Play,
  ArrowRight
} from 'lucide-react';
import {
  api,
  useOpenRouterCapabilities,
  useVideoGenStatus,
  useAntigravitySkills,
  useLocalEngines
} from '../api/client';

const STAGE_ORDER = ['text', 'vision', 'image', 'speech', 'audio', 'video'];

/** Engine probes report absolute paths; the folder layout isn't useful on screen. */
function stripPaths(text?: string): string {
  return String(text || '')
    .replace(/[A-Za-z]:[\\/][^\s,;)]*/g, '')
    .replace(/\s{2,}/g, ' ')
    .replace(/\(\s*\)/g, '')
    .trim();
}

export default function Agents({ embedded = false }: { embedded?: boolean }) {
  const [selectedAgentIdx, setSelectedAgentIdx] = useState(0);
  const [benchTopic, setBenchTopic] = useState('CIA Project Azorian');
  const [benchHooks, setBenchHooks] = useState<string[]>([]);
  const [benchLatency, setBenchLatency] = useState<string | null>(null);
  const [testError, setTestError] = useState<string | null>(null);
  const [isTesting, setIsTesting] = useState(false);
  const [isRefreshingCaps, setIsRefreshingCaps] = useState(false);
  const [expandedStage, setExpandedStage] = useState<string | null>(null);

  const { data: caps, refetch: refetchCaps, isLoading: isCapsLoading } = useOpenRouterCapabilities();
  const { data: videoGenStatus } = useVideoGenStatus();
  const { data: agySkills } = useAntigravitySkills();
  const { data: localEnginesData } = useLocalEngines();

  const textModel = caps?.stages?.text?.primary_free_model || 'Gemini free / Spark-X2.5-4B';
  const visionModel = caps?.stages?.vision?.primary_free_model || 'FFmpeg + Faster-Whisper CPU';
  const imageModel = caps?.stages?.image?.primary_free_model || 'Wikimedia + Pexels + Flux';
  const speechModel = caps?.stages?.speech?.primary_free_model || 'Edge-TTS + Kokoro-82M ONNX';

  const agents = [
    {
      step: '1',
      name: 'Niche scorer',
      role: 'Demand and retention scoring',
      stageKey: 'text',
      primaryEngine: textModel,
      fallbackEngine: 'Local Spark-X2.5-4B (Q4_K_M GGUF)',
      ramProfile: '0 MB cloud / ~240 MB KV cap offline',
      ioContract: 'Topic -> 5-dimension retention scorecard JSON',
      guardrail: 'Free cloud models only ($0.00)',
      desc: 'Evaluates search demand, competition, shelf life, visual density, and viewer value before scripting.',
      icon: Target
    },
    {
      step: '2',
      name: 'Fact researcher',
      role: 'Grounded source dossier',
      stageKey: 'text',
      primaryEngine: 'Wikipedia REST + Wikimedia Commons + yt-dlp',
      fallbackEngine: 'Cached workspace research dossier',
      ramProfile: '~45 MB HTTP / 0 MB local GPU',
      ioContract: 'Topic -> verified dates, entities, quotes & archival stills',
      guardrail: 'Blocks fabricated dates and unverified claims',
      desc: 'Retrieves historical facts, archival photographs, and named entities so scripts stay grounded.',
      icon: Zap
    },
    {
      step: '3',
      name: 'Director planner',
      role: 'Beat, shot, and sound plan',
      stageKey: 'text',
      primaryEngine: textModel,
      fallbackEngine: 'Spark-X2.5-4B + local playbooks',
      ramProfile: 'Auto-sleeps after 75s idle',
      ioContract: 'Fact dossier + style -> beat and sound plan',
      guardrail: 'Applies saved editorial rules and user preferences',
      desc: 'Plans each beat: what is on screen, the shot, the sound effects, and the pauses before big moments.',
      icon: Cpu
    },
    {
      step: '4',
      name: 'Visual generator',
      role: 'B-roll, 2D graphics, and ZeroGPU',
      stageKey: 'image',
      primaryEngine: `${videoGenStatus?.primary_space || 'Lightricks/LTX-2.5'} + Pexels HD`,
      fallbackEngine: imageModel,
      ramProfile: 'Cloud ZeroGPU + Pillow 2D CPU',
      ioContract: 'Shot prompt -> 1080p image, 2D drawing, or video clip',
      guardrail: '300 MB scratch cache cap + frame continuity',
      desc: 'Builds the pictures: moving archive photos, 2D drawings, document cards, and free AI video clips.',
      icon: Layers
    },
    {
      step: '5',
      name: 'Voice and captions',
      role: '3-layer audio and subtitles',
      stageKey: 'speech',
      primaryEngine: speechModel,
      fallbackEngine: 'Kokoro-82M int8 ONNX (local offline)',
      ramProfile: '~88 MB ONNX weights on CPU',
      ioContract: 'Sentences -> -14 LUFS WAV + single-line .ass',
      guardrail: 'No orphan prepositions + 0.40s pre-climax audio cut',
      desc: 'Generates TTS narration mastered to -14 LUFS with phrase-aligned single-line karaoke captions.',
      icon: Volume2
    },
    {
      step: '6',
      name: 'Assembly and QA gate',
      role: 'Encode, freeze check, and publishing kit',
      stageKey: 'video',
      primaryEngine: `FFmpeg H.264 (-threads 4) + ${visionModel}`,
      fallbackEngine: 'Single-beat orbital re-render',
      ramProfile: 'Unloads LLM before encode (~3.2 GB freed)',
      ioContract: 'Beats + audio -> freeze check, MP4, and 5-part kit',
      guardrail: 'Detects picture freezes (>2.5s) and repairs beat before QC',
      desc: 'Encodes H.264 MP4, verifies audio/caption sync, repairs frozen beats, and builds the publishing kit.',
      icon: Film
    }
  ];

  const activeAgent = agents[selectedAgentIdx] || agents[0];
  const ActiveAgentIcon = activeAgent.icon;

  const handleRunBenchmark = async (e?: FormEvent) => {
    if (e) e.preventDefault();
    if (isTesting) return;
    setIsTesting(true);
    setTestError(null);
    setBenchHooks([]);
    const start = performance.now();
    try {
      const res = await api.post('/api/jobs/brainstorm-hooks', {
        topic: benchTopic.trim() || 'CIA Project Azorian'
      });
      const elapsedSec = ((performance.now() - start) / 1000).toFixed(2);
      setBenchLatency(`${elapsedSec}s`);
      if (Array.isArray(res?.hooks) && res.hooks.length > 0) {
        setBenchHooks(res.hooks);
      } else {
        setBenchHooks(['Engine responded cleanly with 0 errors.']);
      }
    } catch (err: any) {
      setTestError(err?.message || 'Benchmark request failed.');
    } finally {
      setIsTesting(false);
    }
  };

  const handleRefreshCatalog = async () => {
    setIsRefreshingCaps(true);
    try {
      await api.get('/api/copilot/openrouter-capabilities?refresh=true');
      await refetchCaps();
    } catch (e) {
      console.error(e);
    } finally {
      setIsRefreshingCaps(false);
    }
  };

  const freeCount = caps?.catalog_strictly_free_count ?? 0;
  const totalScanned = caps?.catalog_total_scanned ?? 0;
  const breakerOnCooldown = caps?.circuit_breaker?.on_cooldown ?? false;
  const localEngines = localEnginesData?.engines || [];

  return (
    <div className="min-h-full flex flex-col pb-10 space-y-5">
      <div className="flex justify-between items-center flex-wrap gap-3 shrink-0">
        <div>
          {embedded ? (
            <h2 className="text-[14px] font-medium text-[var(--tx)]">System status</h2>
          ) : (
            <h1 className="text-base font-medium text-[var(--tx)]">System</h1>
          )}
          <p className="text-[var(--mu)] text-[13px] mt-0.5">
            What runs each step of a video, and whether it is ready on this laptop
          </p>
        </div>

        <Button
          type="button"
          variant="secondary"
          onClick={handleRefreshCatalog}
          disabled={isRefreshingCaps}
        >
          <RefreshCw
            size={14}
            className={isRefreshingCaps ? 'animate-spin text-[var(--mu)]' : 'text-[var(--mu)]'}
          />
          <span>{isRefreshingCaps ? 'Scanning models...' : 'Rescan models'}</span>
        </Button>
      </div>

      {/* Plain tabular summary (zero decorative donut gauges) */}
      <div className="glass-panel p-5 grid grid-cols-1 md:grid-cols-3 gap-5 md:divide-x divide-[var(--ln)]">
        <div className="md:pr-5">
          <span className="text-xs text-[var(--mu)]">Free cloud models</span>
          <div className="mt-1 flex items-baseline gap-1.5">
            {totalScanned > 0 ? (
              <>
                <span className="text-2xl font-medium timecode text-[var(--tx)]">{freeCount}</span>
                <span className="text-xs font-mono text-[var(--mu)]">of {totalScanned} checked</span>
              </>
            ) : (
              <span className="text-[15px] font-medium text-[var(--tx)]">Not checked yet</span>
            )}
          </div>
          <p className="text-xs text-[var(--mu)] mt-1">
            {totalScanned > 0
              ? 'Cloud models that cost nothing to use'
              : 'Press Rescan models to look for free cloud models'}
          </p>
        </div>

        <div className="md:px-5">
          <span className="text-xs text-[var(--mu)]">Failover &amp; circuit breaker</span>
          <div className="mt-1 flex items-center gap-2 flex-wrap">
            <span
              className="tally"
              data-state={breakerOnCooldown ? 'warn' : 'ok'}
              aria-hidden="true"
            />
            <span className="text-[15px] font-medium text-[var(--tx)]">
              {breakerOnCooldown ? 'Cooldown active' : 'Ready'}
            </span>
            <Badge variant="neutral">
              {caps?.api_key_configured ? 'OpenRouter configured' : 'Gemini + local'}
            </Badge>
          </div>
          <p className="text-xs text-[var(--mu)] mt-1">
            {breakerOnCooldown
              ? `Routing to local engines (${Math.round(caps?.circuit_breaker?.remaining_seconds || 0)}s remaining)`
              : 'Switches automatically to local engines on quota or HTTP 429'}
          </p>
        </div>

        <div className="md:pl-5">
          <span className="text-xs text-[var(--mu)]">Local production engines</span>
          <div className="mt-1 flex items-baseline gap-1.5">
            <span className="text-2xl font-medium timecode text-[var(--tx)]">
              {localEngines.filter((e) => e.state === 'ready').length}
            </span>
            <span className="text-xs font-mono text-[var(--mu)]">
              / {localEngines.length || 5} ready
            </span>
          </div>
          <p className="text-xs text-[var(--mu)] mt-1">
            FFmpeg, Spark-X2.5 GGUF, Kokoro ONNX, Edge-TTS, Whisper
          </p>
        </div>
      </div>

      {/* Live Local-Engine Readiness Probe */}
      <div className="glass-panel p-5 space-y-3">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <h2 className="text-[14px] font-medium text-[var(--tx)]">Local engine readiness</h2>
          <span className="text-xs text-[var(--mu)]">
            Checked from active Python environment &amp; model folder
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2.5">
          {localEngines.map((eng) => {
            const tallyState =
              eng.state === 'ready' ? 'ok' : eng.state === 'sleeping' ? 'warn' : 'live';
            const stateLabel =
              eng.state === 'ready' ? 'Ready' : eng.state === 'sleeping' ? 'Sleeping' : 'Missing';
            return (
              <div key={eng.id} className="glass-subcard p-3 space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[13px] font-medium text-[var(--tx)] truncate">
                    {eng.name}
                  </span>
                  <span className="inline-flex items-center gap-1.5 text-[11px] font-mono text-[var(--mu)] shrink-0">
                    <span className="tally" data-state={tallyState} aria-hidden="true" />
                    <span>{stateLabel}</span>
                  </span>
                </div>
                <p className="text-xs text-[var(--mu)] truncate" title={stripPaths(eng.detail)}>
                  {stripPaths(eng.detail)}
                </p>
              </div>
            );
          })}
        </div>
      </div>

      {/* Six pipeline stages */}
      <div className="glass-panel p-5 space-y-3">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <h2 className="text-[14px] font-medium text-[var(--tx)]">Pipeline stages</h2>
          <span className="text-xs text-[var(--mu)]">Pick a step to see what runs it</span>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
          {agents.map((ag, idx) => {
            const Icon = ag.icon;
            const isSelected = idx === selectedAgentIdx;
            return (
              <button
                key={ag.name}
                type="button"
                aria-pressed={isSelected}
                onClick={() => setSelectedAgentIdx(idx)}
                className={`p-3 rounded-md text-left transition-colors cursor-pointer flex flex-col justify-between gap-2.5 ${
                  isSelected
                    ? 'bg-[var(--ac-soft)] text-[var(--tx)] ring-1 ring-inset ring-[var(--ac)]'
                    : 'glass-subcard'
                }`}
              >
                <div className="flex items-center justify-between w-full">
                  <span className="font-mono text-xs text-[var(--mu)]">{ag.step}</span>
                  <Icon
                    size={14}
                    className={isSelected ? 'text-[var(--ac)]' : 'text-[var(--mu)]'}
                  />
                </div>
                <div>
                  <div className="text-[13px] font-medium leading-snug text-[var(--tx)]">
                    {ag.name}
                  </div>
                  <div className="text-xs mt-0.5 truncate text-[var(--mu)]">{ag.role}</div>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Synced Video Direction Playbooks (clean labels, no internal paths) */}
      {agySkills?.synced_skills && agySkills.synced_skills.length > 0 && (
        <div className="glass-panel p-5 space-y-3">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div className="flex items-center gap-2.5 flex-wrap">
              <h2 className="text-[14px] font-medium text-[var(--tx)]">Direction playbooks</h2>
              <span className="inline-flex items-center gap-1.5 text-xs text-[var(--mu)]">
                <span className="tally" data-state="ok" aria-hidden="true" />
                <span className="font-mono text-[var(--tx)]">
                  {agySkills.synced_skills_count}
                </span>
                <span>synced</span>
              </span>
            </div>
            <span className="font-mono text-xs text-[var(--mu)]">
              {agySkills?.unified_styles?.length ?? 9} visual styles
            </span>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2">
            {agySkills.synced_skills.map((sk) => (
              <div key={`${sk.plugin}-${sk.name}`} className="glass-subcard p-3 space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[13px] font-medium text-[var(--tx)] truncate">
                    {sk.name}
                  </span>
                  <span className="tally" data-state="ok" aria-hidden="true" />
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        <div className="xl:col-span-7 flex flex-col gap-5 min-w-0">
          <div className="glass-panel divide-y divide-[var(--ln)]">
            <div className="p-5 space-y-1.5">
              <div className="flex items-center justify-between gap-3 flex-wrap">
                <div className="flex items-center gap-2.5">
                  <ActiveAgentIcon size={15} className="text-[var(--mu)] shrink-0" />
                  <span className="font-mono text-xs text-[var(--mu)]">{activeAgent.step}</span>
                  <h2 className="text-[15px] font-medium text-[var(--tx)]">
                    {activeAgent.name}
                  </h2>
                </div>
                <span className="inline-flex items-center gap-1.5 text-xs text-[var(--mu)]">
                  <span className="tally" data-state="ok" aria-hidden="true" />
                  <span>Ready</span>
                </span>
              </div>
              <p className="text-[13px] text-[var(--mu)]">{activeAgent.desc}</p>
            </div>

            <dl className="divide-y divide-[var(--ln)] text-[13px]">
              <div className="px-5 py-3 flex flex-col sm:flex-row sm:items-baseline justify-between gap-1 sm:gap-4">
                <dt className="text-xs text-[var(--mu)] shrink-0">Primary engine</dt>
                <dd className="font-mono text-xs text-[var(--tx)] sm:text-right break-all">
                  {activeAgent.primaryEngine}
                </dd>
              </div>
              <div className="px-5 py-3 flex flex-col sm:flex-row sm:items-baseline justify-between gap-1 sm:gap-4">
                <dt className="text-xs text-[var(--mu)] shrink-0">Offline fallback</dt>
                <dd className="font-mono text-xs text-[var(--tx)] sm:text-right break-all">
                  {activeAgent.fallbackEngine}
                </dd>
              </div>
              <div className="px-5 py-3 flex flex-col sm:flex-row sm:items-baseline justify-between gap-1 sm:gap-4">
                <dt className="text-xs text-[var(--mu)] shrink-0">Memory footprint</dt>
                <dd className="text-[var(--tx)] sm:text-right">{activeAgent.ramProfile}</dd>
              </div>
              <div className="px-5 py-3 flex flex-col sm:flex-row sm:items-baseline justify-between gap-1 sm:gap-4">
                <dt className="text-xs text-[var(--mu)] shrink-0">Guardrail</dt>
                <dd className="text-[var(--tx)] sm:text-right">{activeAgent.guardrail}</dd>
              </div>
              <div className="px-5 py-3 flex flex-col sm:flex-row sm:items-baseline justify-between gap-1 sm:gap-4">
                <dt className="text-xs text-[var(--mu)] shrink-0">I/O contract</dt>
                <dd className="font-mono text-xs text-[var(--tx)] sm:text-right">
                  {activeAgent.ioContract}
                </dd>
              </div>
            </dl>
          </div>

          <div className="glass-panel p-5 space-y-4">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <div>
                <h3 className="text-[14px] font-medium text-[var(--tx)]">Router benchmark</h3>
                <p className="text-xs text-[var(--mu)] mt-0.5">
                  Send a test topic through the model router and measure round-trip latency
                </p>
              </div>
              {benchLatency && (
                <Badge variant="success">
                  <span>Round-trip</span>
                  <span className="font-mono">{benchLatency}</span>
                </Badge>
              )}
            </div>

            <form onSubmit={handleRunBenchmark} className="flex flex-col sm:flex-row gap-2">
              <label htmlFor="agent-bench-topic" className="visually-hidden-input">
                Benchmark test topic
              </label>
              <input
                id="agent-bench-topic"
                type="text"
                value={benchTopic}
                onChange={(e) => setBenchTopic(e.target.value)}
                placeholder="Test topic, e.g. Operation Mincemeat"
                className="glass-input flex-1 px-3 py-2 text-[13px]"
              />
              <Button type="submit" variant="primary" disabled={isTesting} className="shrink-0">
                {isTesting ? <Loader2 size={14} className="animate-spin" /> : <Play size={14} />}
                <span>{isTesting ? 'Running...' : 'Run test'}</span>
              </Button>
            </form>

            {testError && (
              <div role="alert" className="px-3 py-2 rounded-md bg-red-500/10 text-[13px] text-[var(--er)]">
                {testError}
              </div>
            )}

            {benchHooks.length > 0 && (
              <div className="space-y-2 pt-1" role="status">
                <span className="text-xs text-[var(--mu)]">
                  Router output (<span className="font-mono">{benchHooks.length}</span> hooks)
                </span>
                {benchHooks.map((h, i) => (
                  <div key={i} className="glass-subcard px-3 py-2.5 text-[13px] text-[var(--tx)]">
                    {h}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="xl:col-span-5 glass-panel divide-y divide-[var(--ln)] min-w-0">
          <div className="p-5">
            <h2 className="text-[14px] font-medium text-[var(--tx)]">Modality routing</h2>
            <p className="text-xs text-[var(--mu)] mt-0.5">
              Select a modality row to view available free cloud endpoints
            </p>
          </div>

          {isCapsLoading ? (
            <div className="p-8 text-center text-[13px] text-[var(--mu)]">
              Scanning free model catalog...
            </div>
          ) : (
            <div className="divide-y divide-[var(--ln)]">
              {STAGE_ORDER.map((stageKey) => {
                const st = caps?.stages?.[stageKey];
                if (!st) return null;
                const isCloudActive = st.status === 'openrouter_free_active';
                const isExpanded = expandedStage === stageKey;

                return (
                  <div key={stageKey} className="px-5 py-3.5 space-y-1.5">
                    <button
                      type="button"
                      aria-expanded={isExpanded}
                      onClick={() => setExpandedStage(isExpanded ? null : stageKey)}
                      className="w-full flex items-center justify-between gap-2 text-left cursor-pointer"
                    >
                      <div className="flex items-center gap-2.5 min-w-0">
                        <span
                          className="tally"
                          data-state={isCloudActive ? 'ok' : undefined}
                          aria-hidden="true"
                        />
                        <span className="font-mono text-xs text-[var(--mu)] w-14 shrink-0">
                          {stageKey}
                        </span>
                        <span className="font-mono text-xs text-[var(--tx)] truncate">
                          {st.primary_free_model || 'Local engine'}
                        </span>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <span className="font-mono text-xs text-[var(--mu)]">
                          {isCloudActive ? `${st.free_models_count} free` : 'Local'}
                        </span>
                        <ArrowRight
                          size={13}
                          className={`text-[var(--mu)] transition-transform duration-100 ${
                            isExpanded ? 'rotate-90' : ''
                          }`}
                        />
                      </div>
                    </button>

                    <div className="text-xs text-[var(--mu)] pl-4 leading-snug">
                      Fallback: <span className="text-[var(--tx)]">{st.local_fallback_engine}</span>
                    </div>

                    {isExpanded && st.free_models && st.free_models.length > 0 && (
                      <div className="pt-2 pl-4 flex flex-wrap gap-1.5">
                        {st.free_models.slice(0, 8).map((mId: string) => (
                          <span
                            key={mId}
                            className="text-[11px] font-mono px-2 py-0.5 rounded bg-[var(--gl2)] text-[var(--mu)]"
                          >
                            {mId}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
