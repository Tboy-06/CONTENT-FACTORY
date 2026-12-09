import { useState, useEffect, lazy, Suspense, type FormEvent } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Eye, EyeOff, Sun, Moon, Loader2 } from 'lucide-react';
import {
  useSettings,
  useUpdateSettings,
  useClearAllJobs,
  useClearCache,
  useCacheStatus,
  useFailsafeStatus,
  useTestConnection
} from '../api/client';
import { Button, ConfirmDialog, Tabs, Progress, Meta } from '../components/ui';
import type { StudioTheme } from '../App';

const SystemStatus = lazy(() => import('./Agents'));
const SETTINGS_TABS = ['Models & credentials', 'Audio & appearance', 'Network & storage', 'System'];

const VOICE_PROFILES = [
  {
    id: 'en-US-AndrewMultilingualNeural',
    name: 'Andrew Multilingual',
    role: 'Trailer narrator',
    engine: 'Edge-TTS',
    desc: 'Warm documentary baritone mastered to -14 LUFS'
  },
  {
    id: 'en-US-AvaMultilingualNeural',
    name: 'Ava Multilingual',
    role: 'Documentary narrator',
    engine: 'Edge-TTS',
    desc: 'Measured investigative pacing for history and mystery essays'
  },
  {
    id: 'en-US-BrianMultilingualNeural',
    name: 'Brian Multilingual',
    role: 'Editorial narrator',
    engine: 'Edge-TTS',
    desc: 'Clear, brisk cadence for explainers and short-form essays'
  },
  {
    id: 'am_michael',
    name: 'Michael (offline)',
    role: 'Local offline CPU',
    engine: 'ONNX int8 (88 MB)',
    desc: 'Runs locally on CPU with no network requests'
  }
];

const THEME_MODES: Array<{ id: StudioTheme; label: string; desc: string; Icon: any }> = [
  {
    id: 'dark-glass',
    label: 'Dark',
    desc: 'Low-glare graphite surfaces with cobalt accents',
    Icon: Moon
  },
  {
    id: 'light-glass',
    label: 'Light',
    desc: 'Paper surfaces for daylight editing',
    Icon: Sun
  }
];

type ProviderId = 'ollama' | 'gemini' | 'openrouter' | 'huggingface' | 'pexels' | 'moonshot';

export default function Settings() {
  const { data: initialSettings, isLoading } = useSettings();
  const { data: cache } = useCacheStatus();
  const { data: failsafeStatus } = useFailsafeStatus();
  const updateMutation = useUpdateSettings();
  const clearJobsMutation = useClearAllJobs();
  const clearCacheMutation = useClearCache();
  const testConnectionMutation = useTestConnection();

  const [searchParams, setSearchParams] = useSearchParams();
  const activeTab = searchParams.get('tab') === 'system' ? 'System' : searchParams.get('tab') || 'Models & credentials';
  const setActiveTab = (tab: string) =>
    setSearchParams(tab === 'System' ? { tab: 'system' } : tab === 'Models & credentials' ? {} : { tab }, {
      replace: true
    });
  const [isConfirmResetOpen, setIsConfirmResetOpen] = useState(false);
  const [showSecrets, setShowSecrets] = useState(false);
  const [testingProvider, setTestingProvider] = useState<ProviderId | null>(null);
  const [probeResults, setProbeResults] = useState<
    Partial<Record<ProviderId, { status: string; detail: string; latency_ms?: number }>>
  >({});

  const [activeTheme, setActiveTheme] = useState<StudioTheme>(() => {
    try {
      const saved = localStorage.getItem('cf_studio_theme');
      return saved === 'light-glass' ? 'light-glass' : 'dark-glass';
    } catch {
      return 'dark-glass';
    }
  });

  const runtimeHost = typeof window !== 'undefined' ? window.location.host : '';

  const [settings, setSettings] = useState<any>({
    ollama_model: 'SparkLLM/Spark-X2.5-4B',
    default_voice: 'en-US-AndrewMultilingualNeural',
    default_engine_mode: 'auto',
    force_offline: false,
    custom_domain: runtimeHost,
    telegram_token: '',
    gemini_key: '',
    openrouter_api_key: '',
    hf_token: '',
    pexels_key: '',
    moonshot_api_key: ''
  });
  const [saveStatus, setSaveStatus] = useState<string | null>(null);
  const [saveError, setSaveError] = useState(false);

  useEffect(() => {
    if (initialSettings) {
      setSettings((prev: any) => ({ ...prev, ...initialSettings }));
    }
  }, [initialSettings]);

  const applyThemeFromSettings = (nextTheme: StudioTheme) => {
    setActiveTheme(nextTheme);
    try {
      localStorage.setItem('cf_studio_theme', nextTheme);
      window.dispatchEvent(
        new StorageEvent('storage', { key: 'cf_studio_theme', newValue: nextTheme })
      );
    } catch {
      // ignore storage errors
    }
  };

  const handleSave = async (e?: FormEvent) => {
    if (e) e.preventDefault();
    setSaveError(false);
    try {
      await updateMutation.mutateAsync(settings);
      setSaveStatus('Preferences saved');
      setTimeout(() => setSaveStatus(null), 3500);
    } catch {
      setSaveError(true);
      setSaveStatus('Failed to save preferences');
    }
  };

  const handleTestProvider = async (provider: ProviderId, candidateKey?: string) => {
    setTestingProvider(provider);
    try {
      const res = await testConnectionMutation.mutateAsync({
        provider,
        api_key: candidateKey
      });
      setProbeResults((prev) => ({
        ...prev,
        [provider]: { status: res.status, detail: res.detail, latency_ms: res.latency_ms }
      }));
    } catch (err: any) {
      setProbeResults((prev) => ({
        ...prev,
        [provider]: { status: 'error', detail: err?.message || 'Probe failed' }
      }));
    } finally {
      setTestingProvider(null);
    }
  };

  if (isLoading) {
    return <div className="p-10 text-center text-[13px] text-[var(--mu)]">Loading settings...</div>;
  }

  const activeFrontendHost = settings.custom_domain || runtimeHost || 'Active browser host';
  const activeApiHost = initialSettings?.api_host || 'Configured backend proxy';
  const activeStorageRoot = initialSettings?.storage_root || 'Workspace storage';
  const activeModelsRoot = initialSettings?.models_root || 'Local models root';
  const tempMb = Number(cache?.temp_mb ?? 0);

  // Only the services that need a key you paste in. Built-in playbooks and the local model
  // are always there, so counting them made the total look better than it was.
  const providerReadiness = [
    { name: 'Gemini', ready: Boolean(settings.gemini_key) },
    { name: 'Pexels', ready: Boolean(settings.pexels_key) },
    { name: 'OpenRouter', ready: Boolean(settings.openrouter_api_key) },
    { name: 'Hugging Face', ready: Boolean(settings.hf_token) }
  ];
  const readyCount = providerReadiness.filter((p) => p.ready).length;

  const renderProbeStatus = (provider: ProviderId) => {
    const r = probeResults[provider];
    if (!r) return null;
    const tone =
      r.status === 'ok'
        ? 'text-[var(--ok)]'
        : r.status === 'missing'
        ? 'text-[var(--wa)]'
        : 'text-[var(--er)]';
    return (
      <p className={`text-[11px] font-mono mt-1 ${tone}`}>
        {r.detail}
        {typeof r.latency_ms === 'number' && r.latency_ms > 0 ? ` (${r.latency_ms}ms)` : ''}
      </p>
    );
  };

  return (
    <div className="min-h-full flex flex-col max-w-5xl mx-auto w-full pb-10">
    <form
      onSubmit={handleSave}
      action="/api/settings"
      method="POST"
      className="flex flex-col space-y-5"
    >
      <div className="flex justify-between items-center flex-wrap gap-3 shrink-0">
        <div>
          <h1 className="text-base font-medium text-[var(--tx)]">Settings</h1>
          <p className="text-[var(--mu)] text-[13px] mt-0.5">
            API keys, voice and look, storage, and system status
          </p>
        </div>
        <div className="flex items-center gap-3">
          {saveStatus && (
            <span
              role="status"
              className={`text-xs ${saveError ? 'text-[var(--er)]' : 'text-[var(--ok)]'}`}
            >
              {saveStatus}
            </span>
          )}
          {activeTab !== 'System' && (
            <Button type="submit" variant="primary" disabled={updateMutation.isPending}>
              <span>{updateMutation.isPending ? 'Saving...' : 'Save preferences'}</span>
            </Button>
          )}
        </div>
      </div>

      {activeTab !== 'System' && (
      <div className="glass-panel px-5 py-3.5 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex items-baseline gap-2.5">
          <h2 className="text-[13px] font-medium text-[var(--tx)]">API keys</h2>
          <span className="text-xs text-[var(--mu)]">
            {readyCount} of {providerReadiness.length} added
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs">
          {providerReadiness.map((prov) => (
            <span
              key={prov.name}
              className={`inline-flex items-center gap-1.5 ${
                prov.ready ? 'text-[var(--tx)]' : 'text-[var(--mu)]'
              }`}
            >
              <span
                className="tally"
                data-state={prov.ready ? 'ok' : undefined}
                aria-hidden="true"
              />
              <span>{prov.name}</span>
            </span>
          ))}
        </div>
      </div>
      )}

      <div className="-mb-2">
        <Tabs
          tabs={SETTINGS_TABS}
          activeTab={activeTab}
          onChange={setActiveTab}
          ariaLabel="System settings categories"
        />
      </div>

      {/* Tab 1: Models & credentials */}
      <div
        role="tabpanel"
        aria-label="Models & credentials"
        hidden={activeTab !== 'Models & credentials'}
      >
        {activeTab === 'Models & credentials' && (
          <div className="space-y-5">
            <div className="glass-panel divide-y divide-[var(--ln)]">
              <div className="px-5 py-3.5 flex items-center justify-between flex-wrap gap-2">
                <h2 className="text-[14px] font-medium text-[var(--tx)]">Model routing</h2>
                <span className="font-mono text-xs text-[var(--mu)]">{activeModelsRoot}</span>
              </div>

              <div className="px-5 py-4 grid grid-cols-1 md:grid-cols-12 gap-3 md:items-center">
                <div className="md:col-span-5">
                  <label
                    htmlFor="setting-ollama-model"
                    className="text-[13px] font-medium text-[var(--tx)] block"
                  >
                    Local GGUF / Ollama model
                  </label>
                  <p className="text-xs text-[var(--mu)] mt-0.5 leading-relaxed">
                    Wakes on demand (-c 8192 KV cap), sleeps after 75s idle, and unloads before FFmpeg encoding
                  </p>
                  {renderProbeStatus('ollama')}
                </div>
                <div className="md:col-span-7 flex items-center gap-2">
                  <input
                    id="setting-ollama-model"
                    name="ollama_model"
                    type="text"
                    autoCorrect="off"
                    autoCapitalize="none"
                    spellCheck={false}
                    value={settings.ollama_model || 'SparkLLM/Spark-X2.5-4B'}
                    onChange={(e) => setSettings({ ...settings, ollama_model: e.target.value })}
                    className="glass-input px-3 py-2 font-mono text-xs w-full"
                    placeholder="SparkLLM/Spark-X2.5-4B"
                  />
                  <Button
                    type="button"
                    variant="secondary"
                    disabled={testingProvider === 'ollama'}
                    onClick={() => handleTestProvider('ollama')}
                  >
                    {testingProvider === 'ollama' && <Loader2 size={12} className="animate-spin" />}
                    <span>Test</span>
                  </Button>
                </div>
              </div>

              <label
                htmlFor="setting-force-offline"
                className="px-5 py-4 flex items-center justify-between gap-4 cursor-pointer select-none"
              >
                <div>
                  <span className="text-[13px] font-medium text-[var(--tx)] block">
                    Offline mode only
                  </span>
                  <span className="text-xs text-[var(--mu)]">
                    Disable outbound cloud requests and run strictly on local weights
                  </span>
                </div>
                <input
                  id="setting-force-offline"
                  name="force_offline"
                  type="checkbox"
                  checked={Boolean(settings.force_offline)}
                  onChange={(e) => setSettings({ ...settings, force_offline: e.target.checked })}
                  className="w-4 h-4 accent-[var(--ac)] rounded cursor-pointer shrink-0"
                />
              </label>

              <div className="px-5 py-4 grid grid-cols-1 md:grid-cols-12 gap-3 md:items-center">
                <div className="md:col-span-5">
                  <div className="text-[13px] font-medium text-[var(--tx)]">
                    Default routing mode
                  </div>
                  <p className="text-xs text-[var(--mu)] mt-0.5">
                    Which models write the script. Create uses this unless you change it there.
                  </p>
                </div>
                <fieldset className="md:col-span-7 border-0 m-0 p-0">
                  <legend className="visually-hidden-input">Default routing mode</legend>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5">
                    {[
                      { id: 'auto', label: 'Auto (free)' },
                      { id: 'antigravity_agent', label: 'Director playbooks' },
                      { id: 'openrouter_free', label: 'Free cloud models' },
                      { id: 'offline_spark', label: 'This laptop only' }
                    ].map((m) => {
                      const active = (settings.default_engine_mode || 'auto') === m.id;
                      const id = `settings-engine-${m.id}`;
                      return (
                        <div key={m.id} className="relative">
                          <input
                            id={id}
                            type="radio"
                            name="default_engine_mode"
                            value={m.id}
                            checked={active}
                            onChange={() => setSettings({ ...settings, default_engine_mode: m.id })}
                            className="visually-hidden-input"
                          />
                          <label
                            htmlFor={id}
                            className={`px-2.5 py-2 rounded-md text-xs block text-center cursor-pointer transition-colors ${
                              active
                                ? 'bg-[var(--ac)] text-white font-medium'
                                : 'glass-subcard text-[var(--mu)] hover:text-[var(--tx)]'
                            }`}
                          >
                            {m.label}
                          </label>
                        </div>
                      );
                    })}
                  </div>
                </fieldset>
              </div>
            </div>

            <div className="glass-panel divide-y divide-[var(--ln)]">
              <div className="px-5 py-3.5 flex items-center justify-between flex-wrap gap-2">
                <div>
                  <h2 className="text-[14px] font-medium text-[var(--tx)]">API credentials</h2>
                  <p className="text-xs text-[var(--mu)] mt-0.5">
                    Optional free-tier keys stored locally in <code className="font-mono">.env</code> and masked in API responses
                  </p>
                </div>

                <Button
                  type="button"
                  variant="secondary"
                  aria-pressed={showSecrets}
                  onClick={() => setShowSecrets((prev) => !prev)}
                >
                  {showSecrets ? <EyeOff size={13} /> : <Eye size={13} />}
                  <span>{showSecrets ? 'Hide keys' : 'Show keys'}</span>
                </Button>
              </div>

              {[
                {
                  id: 'setting-gemini-key',
                  field: 'gemini_key',
                  provider: 'gemini' as ProviderId,
                  label: 'Gemini AI Studio',
                  desc: 'Primary free-tier script and vision router',
                  placeholder: 'AIza...'
                },
                {
                  id: 'setting-pexels-key',
                  field: 'pexels_key',
                  provider: 'pexels' as ProviderId,
                  label: 'Pexels API key',
                  desc: 'Free HD archival stock video B-roll search',
                  placeholder: 'Pexels API key...'
                },
                {
                  id: 'setting-openrouter-key',
                  field: 'openrouter_api_key',
                  provider: 'openrouter' as ProviderId,
                  label: 'OpenRouter',
                  desc: 'Restricted strictly to :free models ($0.00)',
                  placeholder: 'sk-or-v1-...'
                },
                {
                  id: 'setting-hf-token',
                  field: 'hf_token',
                  provider: 'huggingface' as ProviderId,
                  label: 'Hugging Face (HF_TOKEN)',
                  desc: 'Free ZeroGPU LTX-2.5 and Wan 2.2 motion clips',
                  placeholder: 'hf_...'
                },
                {
                  id: 'setting-moonshot-key',
                  field: 'moonshot_api_key',
                  provider: 'moonshot' as ProviderId,
                  label: 'Moonshot / Kimi (optional)',
                  desc: 'Optional long-context script routing',
                  placeholder: 'sk-...'
                }
              ].map((cred) => {
                const val = settings[cred.field] || '';
                const isBusy = testingProvider === cred.provider;
                return (
                  <div
                    key={cred.field}
                    className="px-5 py-4 grid grid-cols-1 md:grid-cols-12 gap-3 md:items-center"
                  >
                    <div className="md:col-span-5">
                      <label
                        htmlFor={cred.id}
                        className="text-[13px] font-medium text-[var(--tx)] inline-flex items-center gap-2"
                      >
                        <span
                          className="tally"
                          data-state={val ? 'ok' : undefined}
                          aria-hidden="true"
                        />
                        <span>{cred.label}</span>
                      </label>
                      <p className="text-xs text-[var(--mu)] mt-0.5">{cred.desc}</p>
                      {renderProbeStatus(cred.provider)}
                    </div>
                    <div className="md:col-span-7 flex items-center gap-2">
                      <input
                        id={cred.id}
                        name={cred.field}
                        type={showSecrets ? 'text' : 'password'}
                        autoComplete="off"
                        autoCorrect="off"
                        autoCapitalize="none"
                        spellCheck={false}
                        value={val}
                        onChange={(e) => setSettings({ ...settings, [cred.field]: e.target.value })}
                        className="glass-input px-3 py-2 font-mono text-xs w-full"
                        placeholder={cred.placeholder}
                      />
                      <Button
                        type="button"
                        variant="secondary"
                        disabled={isBusy}
                        onClick={() => handleTestProvider(cred.provider, val)}
                      >
                        {isBusy && <Loader2 size={12} className="animate-spin" />}
                        <span>Test</span>
                      </Button>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </div>

      {/* Tab 2: Audio & appearance */}
      <div
        role="tabpanel"
        aria-label="Audio & appearance"
        hidden={activeTab !== 'Audio & appearance'}
      >
        {activeTab === 'Audio & appearance' && (
          <div className="space-y-5">
            <fieldset className="glass-panel border-0 m-0 p-0">
              <div className="px-5 py-3.5 border-b border-[var(--ln)]">
                <legend className="text-[14px] font-medium text-[var(--tx)] p-0">
                  Default narrator voice (-14 LUFS)
                </legend>
              </div>

              <div className="divide-y divide-[var(--ln)]">
                {VOICE_PROFILES.map((vp) => {
                  const selected =
                    (settings.default_voice || 'en-US-AndrewMultilingualNeural') === vp.id;
                  const inputId = `settings-voice-${vp.id}`;
                  return (
                    <div key={vp.id} className="relative">
                      <input
                        id={inputId}
                        type="radio"
                        name="default_voice"
                        value={vp.id}
                        checked={selected}
                        onChange={() => setSettings({ ...settings, default_voice: vp.id })}
                        className="visually-hidden-input"
                      />
                      <label
                        htmlFor={inputId}
                        className={`px-5 py-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-2 cursor-pointer transition-colors select-none ${
                          selected ? 'bg-[var(--ac-soft)]' : 'hover:bg-[var(--row-hover)]'
                        }`}
                      >
                        <div className="space-y-0.5">
                          <div className="flex items-center gap-2">
                            <span
                              className="tally"
                              data-state={selected ? 'ok' : undefined}
                              aria-hidden="true"
                            />
                            <span className="text-[13px] font-medium text-[var(--tx)]">
                              {vp.name}
                            </span>
                          </div>
                          <p className="text-xs text-[var(--mu)] pl-4">{vp.desc}</p>
                        </div>
                        <Meta
                          className="text-xs text-[var(--mu)] pl-4 sm:pl-0 shrink-0"
                          items={[vp.role, <span className="font-mono">{vp.engine}</span>]}
                        />
                      </label>
                    </div>
                  );
                })}
              </div>
            </fieldset>

            <fieldset className="glass-panel border-0 m-0 p-0">
              <div className="px-5 py-3.5 border-b border-[var(--ln)]">
                <legend className="text-[14px] font-medium text-[var(--tx)] p-0">Appearance</legend>
              </div>

              <div className="divide-y divide-[var(--ln)]">
                {THEME_MODES.map((tm) => {
                  const TIcon = tm.Icon;
                  const isCurrent = activeTheme === tm.id;
                  const inputId = `settings-theme-${tm.id}`;
                  return (
                    <div key={tm.id} className="relative">
                      <input
                        id={inputId}
                        type="radio"
                        name="studio_surface_theme"
                        value={tm.id}
                        checked={isCurrent}
                        onChange={() => applyThemeFromSettings(tm.id)}
                        className="visually-hidden-input"
                      />
                      <label
                        htmlFor={inputId}
                        className={`px-5 py-3.5 flex items-center justify-between gap-3 cursor-pointer transition-colors select-none ${
                          isCurrent ? 'bg-[var(--ac-soft)]' : 'hover:bg-[var(--row-hover)]'
                        }`}
                      >
                        <div className="flex items-center gap-3 min-w-0">
                          <TIcon
                            size={15}
                            className={
                              isCurrent ? 'text-[var(--ac)] shrink-0' : 'text-[var(--mu)] shrink-0'
                            }
                          />
                          <div className="min-w-0">
                            <div className="text-[13px] font-medium text-[var(--tx)]">
                              {tm.label}
                            </div>
                            <div className="text-xs text-[var(--mu)]">{tm.desc}</div>
                          </div>
                        </div>
                        <span className="inline-flex items-center gap-1.5 text-xs text-[var(--mu)] shrink-0">
                          <span
                            className="tally"
                            data-state={isCurrent ? 'ok' : undefined}
                            aria-hidden="true"
                          />
                          <span>{isCurrent ? 'Active' : ''}</span>
                        </span>
                      </label>
                    </div>
                  );
                })}
              </div>
            </fieldset>
          </div>
        )}
      </div>

      {/* Tab 3: Network & storage */}
      <div
        role="tabpanel"
        aria-label="Network & storage"
        hidden={activeTab !== 'Network & storage'}
      >
        {activeTab === 'Network & storage' && (
          <div className="space-y-5">
            <div className="glass-panel divide-y divide-[var(--ln)]">
              <div className="px-5 py-3.5 flex items-center justify-between">
                <h2 className="text-[14px] font-medium text-[var(--tx)]">Network routing</h2>
                <span className="inline-flex items-center gap-1.5 text-xs text-[var(--mu)]">
                  <span className="tally" data-state="ok" aria-hidden="true" />
                  <span>Connected</span>
                </span>
              </div>

              <div className="px-5 py-4 grid grid-cols-1 md:grid-cols-12 gap-3 md:items-center">
                <div className="md:col-span-5">
                  <label
                    htmlFor="setting-custom-domain"
                    className="text-[13px] font-medium text-[var(--tx)] block"
                  >
                    Public host or domain
                  </label>
                  <p className="text-xs text-[var(--mu)] mt-0.5">
                    Used for CORS allowlisting and OpenRouter HTTP-Referer headers
                  </p>
                </div>
                <div className="md:col-span-7">
                  <input
                    id="setting-custom-domain"
                    name="custom_domain"
                    type="text"
                    autoCorrect="off"
                    autoCapitalize="none"
                    spellCheck={false}
                    value={settings.custom_domain || runtimeHost}
                    onChange={(e) => setSettings({ ...settings, custom_domain: e.target.value })}
                    className="glass-input px-3 py-2 font-mono text-xs w-full"
                    placeholder={runtimeHost || 'studio.example.com'}
                  />
                </div>
              </div>

              <div className="px-5 py-3.5 flex items-center justify-between gap-4 text-xs">
                <span className="text-[var(--mu)]">UI origin</span>
                <span className="font-mono text-[var(--tx)] truncate">{activeFrontendHost}</span>
              </div>

              <div className="px-5 py-3.5 flex items-center justify-between gap-4 text-xs">
                <span className="text-[var(--mu)]">Backend API host</span>
                <span className="font-mono text-[var(--tx)] truncate">{activeApiHost}</span>
              </div>
            </div>

            <div className="glass-panel divide-y divide-[var(--ln)]">
              <div className="px-5 py-3.5 flex items-center justify-between flex-wrap gap-2">
                <h2 className="text-[14px] font-medium text-[var(--tx)]">
                  AC power-safe &amp; checkpoint recovery
                </h2>
                <span className="inline-flex items-center gap-1.5 text-xs text-[var(--mu)]">
                  <span
                    className="tally"
                    data-state={failsafeStatus?.sqlite_wal_full_sync !== false ? 'ok' : 'warn'}
                    aria-hidden="true"
                  />
                  <span>
                    {failsafeStatus?.sqlite_wal_full_sync !== false ? 'Protected' : 'Check needed'}
                  </span>
                </span>
              </div>

              <div className="px-5 py-3.5 grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
                <div>
                  <div className="text-[var(--mu)]">SQLite durability</div>
                  <div className="font-mono text-[var(--tx)] mt-0.5">
                    {failsafeStatus?.sqlite_wal_full_sync !== false
                      ? 'WAL + synchronous=FULL'
                      : 'Pending check'}
                  </div>
                </div>
                <div>
                  <div className="text-[var(--mu)]">Atomic state mirrors</div>
                  <div className="font-mono text-[var(--tx)] mt-0.5">
                    {failsafeStatus?.harvest_state_backup_ready
                      ? 'Active (.tmp + fsync + .bak)'
                      : 'Atomic write ready'}
                  </div>
                </div>
                <div>
                  <div className="text-[var(--mu)]">Stage checkpoint resume</div>
                  <div className="font-mono text-[var(--tx)] mt-0.5">
                    {failsafeStatus?.resumed_jobs && failsafeStatus.resumed_jobs.length > 0
                      ? `Resumed jobs: ${failsafeStatus.resumed_jobs.join(', ')}`
                      : 'Auto-resume enabled on boot'}
                  </div>
                </div>
              </div>
            </div>

            <div className="glass-panel divide-y divide-[var(--ln)]">
              <div className="px-5 py-3.5 flex items-center justify-between flex-wrap gap-2">
                <h2 className="text-[14px] font-medium text-[var(--tx)]">Storage and cache</h2>
                <Meta
                  className="text-xs text-[var(--mu)]"
                  items={[
                    <span className="font-mono">{activeStorageRoot}</span>,
                    <span className="font-mono">
                      {cache?.output_mb ?? '0.0'} MB archive ({cache?.output_count ?? 0} renders)
                    </span>
                  ]}
                />
              </div>

              <div className="px-5 py-4 space-y-2">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-[var(--mu)]">Scratch and beat cache</span>
                  <span className="font-mono text-[var(--tx)]">
                    {tempMb.toFixed(1)} / 300.0 MB cap
                  </span>
                </div>
                <Progress
                  value={tempMb}
                  max={300}
                  color={tempMb > 240 ? 'var(--wa)' : 'var(--ac)'}
                  label="Scratch cache usage out of 300 MB cap"
                />
              </div>

              <div className="px-5 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <div className="text-[13px] font-medium text-[var(--tx)]">
                    Clear temporary cache
                  </div>
                  <div className="text-xs text-[var(--mu)] mt-0.5">
                    Removes scratch frames, beat chunks, and temporary clips while keeping finished MP4s and training datasets
                  </div>
                </div>
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => clearCacheMutation.mutate()}
                  disabled={clearCacheMutation.isPending}
                  className="shrink-0"
                >
                  <span>{clearCacheMutation.isPending ? 'Clearing...' : 'Clear cache'}</span>
                </Button>
              </div>

              <div className="px-5 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                <div>
                  <div className="text-[13px] font-medium text-[var(--tx)]">
                    Reset job history
                  </div>
                  <div className="text-xs text-[var(--mu)] mt-0.5">
                    Deletes SQLite job rows and intermediate render caches
                  </div>
                </div>
                <Button
                  type="button"
                  variant="danger"
                  onClick={() => setIsConfirmResetOpen(true)}
                  disabled={clearJobsMutation.isPending}
                  className="shrink-0"
                >
                  <span>{clearJobsMutation.isPending ? 'Resetting...' : 'Reset history'}</span>
                </Button>
              </div>
            </div>
          </div>
        )}
      </div>

      <ConfirmDialog
        isOpen={isConfirmResetOpen}
        title="Reset job history?"
        description="This removes all SQLite job records and intermediate render files while preserving your training datasets."
        confirmLabel="Reset history"
        onConfirm={() => {
          setIsConfirmResetOpen(false);
          clearJobsMutation.mutate();
          clearCacheMutation.mutate();
        }}
        onCancel={() => setIsConfirmResetOpen(false)}
      />
    </form>

      {/* System status has its own forms (router test), so it can't sit inside the settings form. */}
      {activeTab === 'System' && (
        <div role="tabpanel" aria-label="System" className="mt-5">
          <Suspense fallback={<div className="p-10 text-center text-[13px] text-[var(--mu)]">Loading system status...</div>}>
            <SystemStatus embedded />
          </Suspense>
        </div>
      )}

      <footer className="mt-8 pt-4 border-t border-[var(--ln)] flex gap-4 text-xs text-[var(--mu)]">
        <Link to="/privacy" className="hover:text-[var(--tx)]">Privacy</Link>
        <Link to="/terms" className="hover:text-[var(--tx)]">Terms</Link>
      </footer>
    </div>
  );
}
