import { MutationCache, QueryClient } from '@tanstack/react-query';
import { toast } from '../components/Toaster';

/** What an action says when it finishes or fails (shown as a toast). */
type ToastMeta = { success?: string; error?: string };

export const queryClient = new QueryClient({
  // Actions that declare `meta` report their outcome; Review used to swallow failures.
  mutationCache: new MutationCache({
    onSuccess: (_data, _vars, _ctx, mutation) => {
      const meta = mutation.options.meta as ToastMeta | undefined;
      if (meta?.success) toast(meta.success);
    },
    onError: (err, _vars, _ctx, mutation) => {
      const meta = mutation.options.meta as ToastMeta | undefined;
      if (meta?.error) toast(meta.error, { tone: 'error', detail: err instanceof Error ? err.message : String(err) });
    },
  }),
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

/**
 * Throws an Error carrying the backend's own message (FastAPI `detail`) so the UI
 * can show *why* a request failed instead of a generic "POST ... failed".
 */
async function ensureOk(res: Response, method: string, url: string): Promise<Response> {
  if (res.ok) return res;
  let detail = '';
  try {
    const text = await res.text();
    try {
      const parsed = JSON.parse(text);
      const d = parsed?.detail ?? parsed?.message ?? parsed?.error;
      detail = typeof d === 'string' ? d : d ? JSON.stringify(d) : text;
    } catch {
      detail = text;
    }
  } catch {
    // body unreadable; fall back to the status text below
  }
  const reason = (detail || res.statusText || 'Request failed').slice(0, 300);
  const err = new Error(`${reason} (${method} ${url} → ${res.status})`) as Error & { status?: number; detail?: string };
  err.status = res.status;
  err.detail = detail;
  throw err;
}

export const api = {
  get: async (url: string) => {
    const res = await ensureOk(await fetch(url), 'GET', url);
    return res.json();
  },
  post: async (url: string, body?: any) => {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : undefined,
    });
    await ensureOk(res, 'POST', url);
    return res.json();
  },
  put: async (url: string, body?: any) => {
    const res = await fetch(url, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: body ? JSON.stringify(body) : undefined,
    });
    await ensureOk(res, 'PUT', url);
    return res.json();
  },
  delete: async (url: string) => {
    const res = await fetch(url, {
      method: 'DELETE',
    });
    await ensureOk(res, 'DELETE', url);
    return res.json();
  },
  upload: async (url: string, formData: FormData) => {
    const res = await fetch(url, {
      method: 'POST',
      body: formData,
    });
    await ensureOk(res, 'UPLOAD', url);
    return res.json();
  }
};

import { useMutation, useQuery } from '@tanstack/react-query';

export function useJobs() {
  return useQuery({
    queryKey: ['jobs'],
    queryFn: async () => {
      const data = await api.get('/api/jobs');
      return data;
    },
    refetchInterval: 5000, // Poll every 5s
  });
}

export interface VideoContext {
  status: string;
  video_path: string;
  filename: string;
  duration: number;
  dimensions: {
    duration: number;
    width: number;
    height: number;
    aspect_ratio: string;
    fps: number;
  };
  pacing: {
    cuts_count: number;
    avg_cut_interval: number;
    cuts_per_minute: number;
    cut_timestamps: number[];
  };
  audio: {
    total_words: number;
    words_per_minute: number;
    silence_segments: Array<{ start: number; end: number; duration: number }>;
    total_silence_seconds: number;
    transcript: Array<{ start: number | string; end: number | string; text: string }>;
    full_text: string;
  };
  full_text: string;
}

export interface DirectorChatAction {
  action?: string;
  [key: string]: any;
}

export interface DirectorChatResponse {
  status: string;
  message: string;
  actions: DirectorChatAction[];
  executed_actions: any[];
  video_url?: string;
  job_id?: number;
  learned_memory?: {
    learned: boolean;
    source?: string;
    rule_file?: string;
    lesson?: string;
    occurrences?: number;
    active_preferences?: Record<string, any>;
  } | null;
}

export function useAnalyzeVideo() {
  return useMutation({
    mutationFn: async ({ file, jobId, videoPath }: { file?: File; jobId?: number; videoPath?: string }) => {
      const formData = new FormData();
      if (file) formData.append('file', file);
      if (jobId !== undefined && jobId !== null) formData.append('job_id', String(jobId));
      if (videoPath) formData.append('video_path', videoPath);
      return (await api.upload('/api/copilot/analyze-video', formData)) as VideoContext;
    }
  });
}

export function useDirectorChat() {
  return useMutation({
    mutationFn: async ({
      prompt,
      jobId,
      videoContext,
      engineMode = 'auto',
      history,
    }: {
      prompt: string;
      jobId?: number;
      videoContext?: VideoContext | null;
      engineMode?: 'auto' | 'antigravity_agent' | 'offline_spark' | 'openrouter_free' | 'cloud';
      history?: Array<{ role: string; content: string }>;
    }) => {
      const data = await api.post('/api/copilot/chat', {
        prompt,
        job_id: jobId,
        video_context: videoContext,
        engine_mode: engineMode,
        history,
      });
      return data as DirectorChatResponse;
    },
    onSuccess: (data) => {
      if (data.executed_actions && data.executed_actions.length > 0) {
        queryClient.invalidateQueries({ queryKey: ['jobs'] });
      }
      if (data.learned_memory?.learned) {
        queryClient.invalidateQueries({ queryKey: ['learned-rules'] });
      }
    }
  });
}

export function useChat() {
  return useMutation({
    mutationFn: async ({ prompt, system_prompt }: { prompt: string, system_prompt?: string }) => {
      const data = await api.post('/api/copilot/chat', { prompt, system_prompt });
      return data.message || data.response || '';
    }
  });
}

export function useScoreNiche() {
  return useMutation({
    mutationFn: async (niche: string) => {
      const data = await api.post('/api/jobs/score-niche', { niche });
      return data.data;
    }
  });
}

export function useCreateJob() {
  return useMutation({
    mutationFn: async (jobData: any) => {
      const data = await api.post('/api/jobs', jobData);
      return data;
    }
  });
}

export function useCreateInstantJob() {
  return useMutation({
    meta: { success: 'Video started', error: 'The video could not be started' },
    mutationFn: async ({
      topic,
      voice,
      style_preset,
      aspect_ratio,
      duration,
      genre,
      preview_sample = false,
      engine_mode = 'auto',
      custom_script
    }: {
      topic: string;
      voice?: string;
      style_preset?: string;
      aspect_ratio?: string;
      duration?: string;
      genre?: string;
      preview_sample?: boolean;
      engine_mode?: string;
      custom_script?: string;
    }) => {
      const data = await api.post('/api/jobs/instant', {
        topic,
        voice,
        style_preset,
        aspect_ratio,
        duration,
        genre,
        preview_sample,
        engine_mode,
        custom_script
      });
      return data;
    }
  });
}

export function useBrainstormHooks() {
  return useMutation({
    mutationFn: async (topic: string) => {
      const data = await api.post('/api/jobs/brainstorm-hooks', { topic });
      return data.hooks || [];
    }
  });
}

export function useCacheStatus() {
  return useQuery({
    queryKey: ['system-cache'],
    queryFn: async () => {
      return await api.get('/api/jobs/system/cache');
    },
    refetchInterval: 10000,
  });
}

export function useClearCache() {
  return useMutation({
    mutationFn: async () => {
      return await api.post('/api/jobs/system/cache/clear');
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['system-cache'] });
    }
  });
}

export function useRerollVisual() {
  return useMutation({
    meta: { success: 'Shot changed and the video re-rendered', error: 'The shot could not be changed' },
    mutationFn: async ({ jobId, sceneIndex, customPrompt, searchQuery, stylePreset }: { jobId: string | number, sceneIndex: number, customPrompt?: string, searchQuery?: string, stylePreset?: string }) => {
      return await api.post(`/api/jobs/${jobId}/reroll-visual`, {
        scene_index: sceneIndex,
        custom_prompt: customPrompt,
        search_query: searchQuery,
        style_preset: stylePreset,
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
    }
  });
}

export function useRegenerateAudio() {
  return useMutation({
    meta: { success: 'Voiceover re-recorded', error: 'The voiceover could not be re-recorded' },
    mutationFn: async ({ jobId, voice, scenes }: { jobId: string | number, voice?: string, scenes?: any[] }) => {
      return await api.post(`/api/jobs/${jobId}/regenerate-audio`, {
        voice,
        scenes,
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
    }
  });
}

export function useUploadAnchor() {
  return useMutation({
    mutationFn: async ({ jobId, file }: { jobId: string | number, file: File }) => {
      const formData = new FormData();
      formData.append('file', file);
      return await api.upload(`/api/jobs/${jobId}/upload-anchor`, formData);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
    }
  });
}

export function useUploadCustomSceneMedia() {
  return useMutation({
    meta: { success: 'Picture placed in the shot', error: 'The picture could not be used' },
    mutationFn: async ({ jobId, sceneIndex, file }: { jobId: string | number, sceneIndex: number, file: File }) => {
      const formData = new FormData();
      formData.append('file', file);
      return await api.upload(`/api/jobs/${jobId}/scenes/${sceneIndex}/upload-custom-media`, formData);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
    }
  });
}

export function usePublishJob() {
  return useMutation({
    meta: { success: 'Publishing pack ready', error: 'The publishing pack could not be made' },
    mutationFn: async ({ jobId, platforms }: { jobId: string | number, platforms: string[] }) => {
      return await api.post(`/api/jobs/${jobId}/publish`, { platforms });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
    }
  });
}

export function useDeleteJobTemp() {
  return useMutation({
    mutationFn: async (jobId: string | number) => {
      return await api.post(`/api/jobs/${jobId}/delete-temp`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['system-cache'] });
    }
  });
}

export function useDeleteJob() {
  return useMutation({
    meta: { success: 'Video deleted', error: 'The video could not be deleted' },
    mutationFn: async (jobId: string | number) => {
      return await api.delete(`/api/jobs/${jobId}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
      queryClient.invalidateQueries({ queryKey: ['system-cache'] });
    }
  });
}

export function useClearAllJobs() {
  return useMutation({
    mutationFn: async (status?: string) => {
      const qs = status ? `?status=${status}` : '';
      return await api.delete(`/api/jobs${qs}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
      queryClient.invalidateQueries({ queryKey: ['system-cache'] });
    }
  });
}

export function useApproveJob() {
  return useMutation({
    mutationFn: async ({ jobId, notes }: { jobId: string, notes?: string }) => {
      return await api.post(`/api/jobs/${jobId}/approve`, { notes });
    }
  });
}

export function useRejectJob() {
  return useMutation({
    mutationFn: async ({ jobId, reason }: { jobId: string, reason: string }) => {
      return await api.post(`/api/jobs/${jobId}/reject`, { reason });
    }
  });
}

export function useSettings() {
  return useQuery({
    queryKey: ['settings'],
    queryFn: async () => {
      return await api.get('/api/settings');
    }
  });
}

export function useUpdateSettings() {
  return useMutation({
    mutationFn: async (settings: any) => {
      return await api.post('/api/settings', settings);
    }
  });
}

// Mock for capabilities since it's missing from the backend
export function useCapabilities() {
  return useQuery({
    queryKey: ['capabilities'],
    queryFn: async () => {
      return await api.get('/api/capabilities');
    }
  });
}

export function useSpend() {
  return useQuery({
    queryKey: ['spend'],
    queryFn: async () => {
      const data = await api.get('/api/jobs/spend');
      return data.total_spend;
    }
  });
}

export interface ThumbnailVariant {
  id: number;
  name: string;
  thumb_16x9: string;
  thumb_9x16: string;
  style: string;
  badge: string;
}

export interface ThumbnailPackage {
  status: string;
  job_id: number;
  variants: ThumbnailVariant[];
  ab_titles: string[];
}

export function useJobThumbnails(jobId?: string | number) {
  return useQuery({
    queryKey: ['job-thumbnails', jobId],
    queryFn: async () => {
      if (!jobId) return null;
      return (await api.get(`/api/jobs/${jobId}/thumbnails`)) as ThumbnailPackage;
    },
    enabled: !!jobId,
  });
}

export function useRegenerateThumbnails() {
  return useMutation({
    meta: { success: 'Thumbnails remade', error: 'The thumbnails could not be remade' },
    mutationFn: async (jobId: string | number) => {
      return (await api.post(`/api/jobs/${jobId}/thumbnails/generate`)) as ThumbnailPackage;
    },
    onSuccess: (_, jobId) => {
      queryClient.invalidateQueries({ queryKey: ['job-thumbnails', jobId] });
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
    }
  });
}

export interface ViralShort {
  id: number;
  title: string;
  start: number;
  end: number;
  duration: number;
  video_url: string;
  thumb_url?: string;
  hook_text?: string;
}

export function useSliceViralShorts() {
  return useMutation({
    mutationFn: async (payload: {
      video_path?: string;
      youtube_url?: string;
      job_id?: number;
      target_count?: number;
      min_duration?: number;
      max_duration?: number;
    }) => {
      return await api.post('/api/copilot/slice-viral-shorts', payload);
    }
  });
}

export interface LearnedRule {
  file: string;
  category: string;
  occurrences: number;
  lesson: string;
  context_topic?: string;
  score?: number;
}

export interface LearnedRulesResponse {
  status: string;
  total_rules: number;
  rules: LearnedRule[];
  preferences?: {
    max_headline_words?: number | null;
    max_beat_duration?: number | null;
    preferred_grade?: string | null;
    preferred_voice?: string | null;
    banned_templates?: string[];
    custom_directives?: string[];
    updated_at?: string | null;
  };
}

export function useLearnedRules(topic?: string) {
  return useQuery({
    queryKey: ['learned-rules', topic],
    queryFn: async (): Promise<LearnedRulesResponse> => {
      const url = topic ? `/api/copilot/learned-rules?topic=${encodeURIComponent(topic)}` : '/api/copilot/learned-rules';
      return await api.get(url);
    },
    refetchInterval: 15000,
  });
}

export interface SubRoomQuota {
  count: number;
  target: number;
  status: 'OPEN' | 'FULL';
}

export interface HouseQuota {
  count: number;
  target: number;
  status: 'OPEN' | 'FULL';
  sub_rooms: Record<string, SubRoomQuota>;
}

export interface HouseQuotasResponse {
  status: string;
  data: {
    total_records: number;
    target_total: number;
    milestone_step?: number;
    current_milestone_cap?: number;
    milestone_status?: string;
    harvester_active?: boolean;
    render_lock_active?: boolean;
    state_age_seconds?: number | null;
    last_harvested_item?: {
      house: string;
      sub_room: string;
      genre: string;
      preview: string;
      timestamp?: string;
    } | null;
    counts?: Record<string, number>;
    houses: Record<string, HouseQuota>;
    last_updated?: string;
    /** Rows training can use after repeats and off-topic rows are left out. */
    /** The count over time, recorded by the studio (oldest first; t in epoch seconds). */
    history?: { t: number; rows: number; usable: number }[];
    usable?: {
      usable_total: number;
      usable_by_house: Record<string, number>;
      left_out: Record<string, number>;
    };
  };
}

export function useHouseQuotas() {
  return useQuery({
    queryKey: ['house-quotas'],
    queryFn: async (): Promise<HouseQuotasResponse> => {
      return await api.get('/api/copilot/house-quotas');
    },
    refetchInterval: 2500, // Real-time 2.5s telemetry polling
  });
}

export function useContinueHarvesterMilestone() {
  return useMutation({
    mutationFn: async () => {
      return await api.post('/api/copilot/harvester/continue-milestone');
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['house-quotas'] });
    },
  });
}

export function useRecutGenre() {
  return useMutation({
    mutationFn: async ({ jobId, genre }: { jobId: number; genre: string }) => {
      return await api.post('/api/copilot/recut-genre', { job_id: jobId, genre });
    },
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ['job', variables.jobId] });
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
    }
  });
}

export interface OpenRouterStageReport {
  status: string;
  free_models_count: number;
  free_models: string[];
  primary_free_model: string | null;
  local_fallback_engine: string;
}

export interface OpenRouterCapabilitiesReport {
  strict_zero_cost_lock: boolean;
  api_key_configured: boolean;
  harvester_openrouter_enabled: boolean;
  catalog_total_scanned: number;
  catalog_strictly_free_count: number;
  last_catalog_refresh_epoch: number;
  circuit_breaker: {
    on_cooldown: boolean;
    remaining_seconds: number;
    last_status_code: number | null;
    last_reason: string | null;
  };
  stages: Record<string, OpenRouterStageReport>;
}

export function useOpenRouterCapabilities() {
  return useQuery({
    queryKey: ['openrouter-capabilities'],
    queryFn: async (): Promise<OpenRouterCapabilitiesReport> => {
      return await api.get('/api/copilot/openrouter-capabilities');
    },
    refetchInterval: 30000,
  });
}

export function useVideoGenStatus() {
  return useQuery({
    queryKey: ['video-gen-status'],
    queryFn: async () => {
      return await api.get('/api/jobs/video-gen/status');
    },
    refetchInterval: 15000,
  });
}

export function useGenerateBeatVideo() {
  return useMutation({
    mutationFn: async ({
      jobId,
      beatId,
      prompt,
      imagePath,
      duration = 4.0,
      engine = 'hf_ltx25',
    }: {
      jobId: string | number;
      beatId: string | number;
      prompt?: string;
      imagePath?: string;
      duration?: number;
      engine?: 'hf_ltx25' | 'hf_wan22' | 'auto';
    }) => {
      return await api.post(`/api/jobs/${jobId}/beats/${beatId}/generate-video`, {
        prompt,
        image_path: imagePath,
        duration,
        engine,
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
      queryClient.invalidateQueries({ queryKey: ['video-gen-status'] });
    },
  });
}

export interface ManifestHistoryEntry {
  version: number;
  action_label: string;
  timestamp?: number;
}

export function useManifestHistory(jobId?: string | number) {
  return useQuery({
    queryKey: ['manifest-history', String(jobId ?? '')],
    queryFn: async (): Promise<{ status: string; job_id: number; versions: ManifestHistoryEntry[] }> => {
      if (!jobId) return { status: 'success', job_id: 0, versions: [] };
      return await api.get(`/api/copilot/jobs/${jobId}/history`);
    },
    enabled: Boolean(jobId),
    refetchInterval: 8000,
  });
}

export function useRollbackManifest() {
  return useMutation({
    meta: { success: 'Undone: the earlier version is back', error: 'The undo did not work' },
    mutationFn: async ({
      jobId,
      version,
      reRender = true,
    }: {
      jobId: string | number;
      version?: number;
      reRender?: boolean;
    }) => {
      return await api.post(`/api/copilot/jobs/${jobId}/rollback`, {
        version,
        re_render: reRender,
      });
    },
    onSuccess: (_data, variables) => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
      queryClient.invalidateQueries({ queryKey: ['manifest-history', String(variables.jobId)] });
    },
  });
}

export interface AntigravitySkillEntry {
  name: string;
  plugin: string;
  description: string;
  references: string[];
  scripts: string[];
  portable_path: string;
}

export interface AntigravitySkillsReport {
  status: string;
  mode: string;
  plugins_root_label: string;
  plugins_found: string[];
  synced_skills_count: number;
  synced_skills: AntigravitySkillEntry[];
  qa_script_available: boolean;
  sdk_installed: boolean;
  ls_reachable: boolean;
  agent_execution_backend: string;
  unified_styles: Array<{
    id: string;
    code: string;
    label: string;
    short_label: string;
    category: string;
    cpm: string;
    legacy_genre: string;
    default_grade: string;
    default_preset: string;
    desc: string;
  }>;
}

export function useAntigravitySkills() {
  return useQuery({
    queryKey: ['antigravity-skills'],
    queryFn: async (): Promise<AntigravitySkillsReport> => {
      return await api.get('/api/copilot/antigravity-skills');
    },
    refetchInterval: 30000,
  });
}

export interface PublishingKitData {
  topic: string;
  style_id: string;
  aspect_ratio: string;
  thumbnail_concepts: Array<{
    id: number;
    angle: string;
    poster_copy: string;
    visual_concept: string;
    thumb_16x9?: string | null;
    thumb_9x16?: string | null;
  }>;
  ab_titles: string[];
  chapters: Array<{ timestamp: string; seconds: number; title: string }>;
  seo_description: string;
  hashtags: string;
  pinned_comment: string;
  shorts_crosscut_plan: Array<{
    cut_id: string;
    format: string;
    cold_open_hook: string;
    climax_loop_bridge: string;
    caption_rule: string;
  }>;
  checklist: Array<{ item: string; passed: boolean }>;
}

export function useJobPublishingKit(jobId?: string | number) {
  return useQuery({
    queryKey: ['job-publishing-kit', String(jobId ?? '')],
    queryFn: async (): Promise<{ status: string; job_id: number; publishing_kit: PublishingKitData } | null> => {
      if (!jobId) return null;
      return await api.get(`/api/jobs/${jobId}/publishing-kit`);
    },
    enabled: Boolean(jobId),
  });
}

// Fingerprint of a finished 20s sample (null while rendering or when files are missing).
// Keyed under 'jobs' so any job refresh also refreshes it.
export function usePreviewFingerprint(jobId?: string | number, enabled = true) {
  return useQuery({
    queryKey: ['jobs', String(jobId ?? ''), 'preview-fingerprint'],
    queryFn: async (): Promise<string | null> => {
      if (!jobId) return null;
      const detail: { preview_fingerprint?: string | null } = await api.get(`/api/jobs/${jobId}`);
      return detail?.preview_fingerprint ?? null;
    },
    enabled: Boolean(jobId) && enabled,
  });
}

export function useRenderFullDocumentary() {
  return useMutation({
    meta: { success: 'Full video render started', error: 'The full render could not start' },
    // previewFingerprint identifies the exact sample the user reviewed; the backend
    // refuses the full render if the sample changed since.
    mutationFn: async ({ jobId, previewFingerprint }: { jobId: string | number; previewFingerprint: string }) => {
      return await api.post(`/api/jobs/${jobId}/render-full`, { preview_fingerprint: previewFingerprint });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
    },
  });
}

export interface FailsafeStatus {
  status: string;
  ac_direct_mode: boolean;
  sqlite_wal_full_sync: boolean;
  atomic_json_backups: boolean;
  stage_checkpoint_resume?: boolean;
  harvest_state_backup_ready?: boolean;
  render_lock_active?: boolean;
  last_boot_check?: string | null;
  repaired_files?: string[];
  resumed_jobs?: number[];
}

export function useFailsafeStatus() {
  return useQuery({
    queryKey: ['failsafe-status'],
    queryFn: async (): Promise<FailsafeStatus> => {
      return await api.get('/api/system/failsafe');
    },
    refetchInterval: 20000,
  });
}

export function useTeachDirectorRule() {
  return useMutation({
    mutationFn: async ({
      lesson_rule,
      context_topic = 'Global Studio Preference',
      category = 'user_preference',
    }: {
      lesson_rule: string;
      context_topic?: string;
      category?: string;
    }) => {
      return await api.post('/api/copilot/log-mistake', {
        lesson_rule,
        context_topic,
        category,
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['learned-rules'] });
    },
  });
}

export function useDeleteLearnedRule() {
  return useMutation({
    mutationFn: async (ruleFile: string) => {
      return await api.delete(`/api/copilot/learned-rules/${encodeURIComponent(ruleFile)}`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['learned-rules'] });
    },
  });
}

export function useRejectAndRedoJob() {
  return useMutation({
    mutationFn: async ({
      jobId,
      reason,
      auto_redo = true,
    }: {
      jobId: string | number;
      reason: string;
      auto_redo?: boolean;
    }) => {
      return await api.post(`/api/jobs/${jobId}/reject`, { reason, auto_redo });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
      queryClient.invalidateQueries({ queryKey: ['learned-rules'] });
    },
  });
}

export interface LocalEngineStatus {
  id: string;
  name: string;
  state: 'ready' | 'sleeping' | 'missing';
  detail: string;
}

export function useLocalEngines() {
  return useQuery({
    queryKey: ['local-engines'],
    queryFn: async (): Promise<{ status: string; engines: LocalEngineStatus[] }> => {
      return await api.get('/api/system/local-engines');
    },
    refetchInterval: 30000,
  });
}

export function useTestConnection() {
  return useMutation({
    mutationFn: async ({
      provider,
      api_key,
    }: {
      provider: 'ollama' | 'gemini' | 'openrouter' | 'huggingface' | 'pexels' | 'moonshot';
      api_key?: string;
    }): Promise<{ status: 'ok' | 'missing' | 'error'; provider: string; detail: string; latency_ms: number }> => {
      return await api.post('/api/settings/test-connection', { provider, api_key });
    },
  });
}

export function useUpdateLearnedPreferences() {
  return useMutation({
    mutationFn: async (updates: {
      max_headline_words?: number | null;
      max_beat_duration?: number | null;
      preferred_grade?: string | null;
      preferred_voice?: string | null;
      banned_templates?: string[] | null;
      custom_directives?: string[] | null;
    }) => {
      return await api.put('/api/copilot/preferences', updates);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['learned-rules'] });
    },
  });
}

export function useVoicePreview() {
  return useMutation({
    mutationFn: async (voice: string): Promise<{ status: string; voice: string; audio_url: string }> => {
      return await api.get(`/api/jobs/voice-preview?voice=${encodeURIComponent(voice)}`);
    },
  });
}

export function useCancelJob() {
  return useMutation({
    meta: { success: 'Video stopped', error: 'The video could not be stopped' },
    mutationFn: async (jobId: string | number) => {
      return await api.post(`/api/jobs/${jobId}/cancel`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
    },
  });
}

export function useRetryJob() {
  return useMutation({
    meta: { success: 'Resuming from the last saved step', error: 'The video could not be resumed' },
    mutationFn: async (jobId: string | number) => {
      return await api.post(`/api/jobs/${jobId}/retry`);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['jobs'] });
    },
  });
}
