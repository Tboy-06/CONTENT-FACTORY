import React, { useState, useRef, useEffect, ChangeEvent } from 'react';
import { 
  Clapperboard,
  X, 
  Send, 
  Upload, 
  Film, 
  Sliders, 
  Zap, 
  Loader2, 
  CheckCircle2, 
  RotateCcw,
  ChevronDown, 
  ChevronUp, 
  Layers, 
  FileText,
  Play,
  Download,
  Scissors,
  Link as LinkIcon,
  Brain
} from 'lucide-react';
import { Button } from './ui';
import { 
  useAnalyzeVideo, 
  useDirectorChat, 
  useLearnedRules,
  useHouseQuotas,
  useRecutGenre,
  useManifestHistory,
  useRollbackManifest,
  VideoContext, 
  DirectorChatResponse 
} from '../api/client';
import { useNavigate } from 'react-router-dom';
import { UNIFIED_STYLES } from '../lib/directorStyles';

interface Message {
  id: string;
  role: 'user' | 'director';
  content: string;
  actions?: any[];
  executedActions?: any[];
  videoUrl?: string;
  newJobId?: number;
  timestamp: Date;
}

interface DirectorChatDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  jobId?: number;
  onVideoUpdated?: (newVideoUrl: string) => void;
}

export default function DirectorChatDrawer({
  isOpen,
  onClose,
  jobId,
  onVideoUpdated
}: DirectorChatDrawerProps) {
  const navigate = useNavigate();
  const [engineMode, setEngineMode] = useState<'auto' | 'antigravity_agent' | 'offline_spark' | 'openrouter_free' | 'cloud'>('auto');
  const [prompt, setPrompt] = useState('');
  const [messages, setMessages] = useState<Message[]>([]);
  const [videoContext, setVideoContext] = useState<VideoContext | null>(null);
  const [showTranscript, setShowTranscript] = useState(false);
  const [showUrlInput, setShowUrlInput] = useState(false);
  const [showLearnedRules, setShowLearnedRules] = useState(false);
  const [showHouseQuotas, setShowHouseQuotas] = useState(false);
  const [isRecutting, setIsRecutting] = useState(false);
  const [ytUrl, setYtUrl] = useState('');
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const analyzeMutation = useAnalyzeVideo();
  const chatMutation = useDirectorChat();
  const { data: learnedData } = useLearnedRules();
  const { data: houseQuotasData } = useHouseQuotas();
  const recutMutation = useRecutGenre();
  const { data: manifestHistoryData } = useManifestHistory(jobId);
  const rollbackMutation = useRollbackManifest();
  const historyVersions = manifestHistoryData?.versions || [];
  const latestUndoVersion = historyVersions.length > 0 ? historyVersions[historyVersions.length - 1] : null;

  const handleRecutGenre = async (targetGenre: string) => {
    if (!jobId || isRecutting) return;
    setIsRecutting(true);
    setStatusMsg(`Re-cutting Job #${jobId} with genre: ${targetGenre}...`);
    try {
      const res = await recutMutation.mutateAsync({ jobId, genre: targetGenre });
      if (res?.video_url && onVideoUpdated) {
        onVideoUpdated(res.video_url);
      }
      setMessages(prev => [
        ...prev,
        {
          id: String(Date.now()),
          role: 'director',
          content: `**Job #${jobId} Re-Cut Completed**\n\nGenre applied: \`${targetGenre}\`.\nTimeline re-rendered with new pacing physics, visual grade, and audio ducking.`,
          videoUrl: res?.video_url,
          timestamp: new Date()
        }
      ]);
    } catch (err: any) {
      setMessages(prev => [
        ...prev,
        {
          id: String(Date.now()),
          role: 'director',
          content: `[ALERT] Error re-cutting job: ${err.message || err}`,
          timestamp: new Date()
        }
      ]);
    } finally {
      setIsRecutting(false);
      setStatusMsg(null);
    }
  };

  // Scroll to bottom on new message
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, chatMutation.isPending]);

  // Initial welcome message if conversation is empty
  useEffect(() => {
    if (messages.length === 0) {
      setMessages([
        {
          id: 'welcome',
          role: 'director',
          content: jobId 
            ? `AI Creative Director standing by for **Job #${jobId}**. You can instruct me in natural language to re-render timeline beats, swap forensic document styles, change pacing, or re-grade shots.`
            : `AI Creative Director standing by. Upload any reference or raw video to deconstruct its pacing and edit it, or type your creative instructions.`,
          timestamp: new Date()
        }
      ]);
    }
  }, [jobId]);

  if (!isOpen) return null;

  // Handle Video Upload & Deconstruction
  const handleFileUpload = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setStatusMsg(`Ingesting & analyzing ${file.name}...`);
    try {
      const res = await analyzeMutation.mutateAsync({ file });
      setVideoContext(res);
      setStatusMsg(null);
      setMessages(prev => [
        ...prev,
        {
          id: String(Date.now()),
          role: 'director',
          content: `**Video Deconstructed Successfully**: \`${file.name}\`\n\n` +
            `• **Pacing**: ${res.pacing?.cuts_per_minute || 0} cuts/min (cut every ${res.pacing?.avg_cut_interval || 0}s)\n` +
            `• **Dialogue**: ${res.audio?.words_per_minute || 0} WPM (${res.audio?.total_words || 0} spoken words)\n` +
            `• **Dead Air**: ${res.audio?.total_silence_seconds || 0}s silence detected\n` +
            `• **Dimensions**: ${res.dimensions?.width}x${res.dimensions?.height} (${res.dimensions?.aspect_ratio})`,
          timestamp: new Date()
        }
      ]);
    } catch (err: any) {
      setStatusMsg(`Analysis failed: ${err.message || err}`);
    }
  };

  // Handle Deconstructing Current Job Video
  const handleDeconstructCurrentJob = async () => {
    if (!jobId) return;
    setStatusMsg(`Deconstructing Job #${jobId} video...`);
    try {
      const res = await analyzeMutation.mutateAsync({ jobId });
      setVideoContext(res);
      setStatusMsg(null);
      setMessages(prev => [
        ...prev,
        {
          id: String(Date.now()),
          role: 'director',
          content: `**Job #${jobId} Storyboard Deconstructed**:\n\n` +
            `• **Pacing**: ${res.pacing?.cuts_per_minute || 0} cuts/min (avg cut ${res.pacing?.avg_cut_interval || 0}s)\n` +
            `• **Pacing Rhythm**: ${res.pacing?.cuts_count ?? 0} cuts across ${res.duration ?? 0}s (${res.dimensions?.aspect_ratio || '9:16'})\n` +
            `• **Narration**: ${res.audio?.words_per_minute || 0} WPM (${res.audio?.total_words || 0} words)\n` +
            `What modifications would you like me to execute?`,
          timestamp: new Date()
        }
      ]);
    } catch (err: any) {
      setStatusMsg(`Job analysis failed: ${err.message || err}`);
    }
  };

  // Send Director Chat Command
  const handleSendMessage = async (textToSend?: string) => {
    const text = (textToSend || prompt).trim();
    if (!text || chatMutation.isPending) return;

    const userMsg: Message = {
      id: String(Date.now()),
      role: 'user',
      content: text,
      timestamp: new Date()
    };

    setMessages(prev => [...prev, userMsg]);
    if (!textToSend) setPrompt('');

    try {
      const historyPayload = messages.map(m => ({
        role: m.role === 'user' ? 'user' : 'assistant',
        content: m.content
      }));

      const res: DirectorChatResponse = await chatMutation.mutateAsync({
        prompt: text,
        jobId,
        videoContext,
        engineMode,
        history: historyPayload
      });

      const learnedNote = res.learned_memory?.learned
        ? `\n\n---\n**Saved to Self-Learning Memory:** \`${res.learned_memory.lesson || text}\``
        : '';

      const directorMsg: Message = {
        id: String(Date.now() + 1),
        role: 'director',
        content: (res.message || 'Operation executed.') + learnedNote,
        actions: res.actions,
        executedActions: res.executed_actions,
        videoUrl: res.video_url,
        newJobId: res.job_id,
        timestamp: new Date()
      };

      setMessages(prev => [...prev, directorMsg]);

      // If video was updated, notify parent player
      if (res.video_url && onVideoUpdated) {
        onVideoUpdated(res.video_url);
      }
    } catch (err: any) {
      setMessages(prev => [
        ...prev,
        {
          id: String(Date.now() + 1),
          role: 'director',
          content: `[ALERT] Error executing director instruction: ${err.message || err}`,
          timestamp: new Date()
        }
      ]);
    }
  };

  const quickPrompts = jobId ? [
    "Extract top 3 viral shorts from this",
    "Change Beat 3 to radar map flyover with headline TARGET DETECTED",
    "Switch Beat 5 to grade teal_split",
    "Boost pacing: tighten timeline cuts",
    "Swap Beat 7 to declassified dossier with yellow highlighter"
  ] : [
    "Extract top 3 viral shorts from this video",
    "Clone this pacing into a video about CIA Project Azorian",
    "Cut dead air pauses and burn yellow subtitles",
    "Apply 35mm hard black-and-white film grade"
  ];

  return (
    <div className="light-adapt-surface fixed inset-y-0 right-0 z-50 w-full sm:w-[500px] md:w-[560px] bg-[var(--shell-bg)] border-l border-[var(--shell-border)] shadow-2xl flex flex-col backdrop-blur-2xl animate-in slide-in-from-right duration-200 text-[var(--tx)]">
      
      {/* Top Header */}
      <div className="p-4 border-b border-[var(--ln-subtle)] flex items-center justify-between bg-[var(--gl)]">
        <div className="flex items-center gap-2.5">
          <div className="p-2 rounded-xl bg-amber-500/15 border border-amber-500/30 text-amber-600 dark:text-amber-400">
            <Clapperboard size={18} />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-bold text-[var(--tx)] tracking-wide">Director Command Studio</h2>
              {jobId && (
                <span className="text-[10px] uppercase font-bold px-2 py-0.5 rounded-lg bg-blue-600/15 border border-blue-500/30 text-blue-600 dark:text-blue-400">
                  Job #{jobId}
                </span>
              )}
            </div>
            <p className="text-[11px] text-[var(--mu)]">Agentic timeline commands & video deconstruction</p>
          </div>
        </div>

        <button 
          onClick={onClose}
          className="p-1.5 text-[var(--mu)] hover:text-[var(--tx)] rounded-lg hover:bg-[var(--gl2)] transition-colors cursor-pointer"
          title="Close Director Studio"
        >
          <X size={18} />
        </button>
      </div>

      {/* Model Engine Selector */}
      <div className="px-4 py-2.5 border-b border-[var(--ln-subtle)] bg-[var(--gl)] flex items-center justify-between text-xs gap-2">
        <span className="text-[var(--mu)] font-semibold flex items-center gap-1.5 shrink-0">
          <Sliders size={13} />
          Model Router:
        </span>
        <div className="flex items-center gap-1 bg-[var(--gl2)] p-0.5 rounded-xl border border-[var(--input-border)] overflow-x-auto">
          <button
            onClick={() => setEngineMode('offline_spark')}
            className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold transition-all flex items-center gap-1.5 cursor-pointer ${
              engineMode === 'offline_spark'
                ? 'bg-emerald-600 text-white shadow-xs preserve-white'
                : 'text-[var(--mu)] hover:text-[var(--tx)]'
            }`}
            title="Local Ollama Spark-X2.5-4B (0 MB VRAM, 100% Offline, $0 Spend)"
          >
            <span className="w-1.5 h-1.5 rounded-sm bg-emerald-400"></span>
            Offline Spark
          </button>

          <button
            onClick={() => setEngineMode('auto')}
            className={`px-2 py-1 rounded-lg text-[11px] font-semibold transition-all flex items-center gap-1.5 cursor-pointer ${
              engineMode === 'auto'
                ? 'bg-blue-600 text-white shadow-xs preserve-white'
                : 'text-[var(--mu)] hover:text-[var(--tx)]'
            }`}
            title="Auto Hybrid Waterfall (Gemini AI Studio -> OpenRouter :free -> Pollinations -> Local Spark)"
          >
            <span className="w-1.5 h-1.5 rounded-sm bg-sky-300"></span>
            Auto Hybrid
          </button>

          <button
            onClick={() => setEngineMode('antigravity_agent')}
            className={`px-2 py-1 rounded-lg text-[11px] font-semibold transition-all flex items-center gap-1.5 cursor-pointer ${
              engineMode === 'antigravity_agent'
                ? 'bg-indigo-600 text-white shadow-xs preserve-white'
                : 'text-[var(--mu)] hover:text-[var(--tx)]'
            }`}
            title="Mode 3 Antigravity Hybrid Agent (Live SKILL.md Sync + Optional SDK)"
          >
            <span className="w-1.5 h-1.5 rounded-sm bg-indigo-300"></span>
            Antigravity
          </button>

          <button
            onClick={() => setEngineMode('openrouter_free')}
            className={`px-2 py-1 rounded-lg text-[11px] font-semibold transition-all flex items-center gap-1.5 cursor-pointer ${
              engineMode === 'openrouter_free'
                ? 'bg-amber-500 text-slate-950 shadow-xs'
                : 'text-[var(--mu)] hover:text-[var(--tx)]'
            }`}
            title="Strictly-Free ($0.00 :free) OpenRouter 6-Stage Router"
          >
            <span className="w-1.5 h-1.5 rounded-sm bg-amber-300"></span>
            OpenRouter $0
          </button>

          <button
            onClick={() => setEngineMode('cloud')}
            className={`px-2.5 py-1 rounded-lg text-[11px] font-semibold transition-all flex items-center gap-1.5 cursor-pointer ${
              engineMode === 'cloud'
                ? 'bg-cyan-600 text-white shadow-xs preserve-white'
                : 'text-[var(--mu)] hover:text-[var(--tx)]'
            }`}
            title="Cloud Models (Gemini / Kimi K3)"
          >
            <span className="w-1.5 h-1.5 rounded-sm bg-cyan-300"></span>
            Cloud
          </button>
        </div>
      </div>

      {/* Video Deconstruction Bar */}
      <div className="px-4 py-2 border-b border-[var(--ln-subtle)] bg-[var(--gl)] flex items-center justify-between gap-2 text-xs">
        <input 
          type="file"
          ref={fileInputRef}
          onChange={handleFileUpload}
          accept="video/mp4,video/quicktime,video/webm"
          className="hidden"
        />

        <div className="flex items-center gap-2 overflow-x-auto py-0.5">
          <Button
            variant="ghost"
            onClick={() => fileInputRef.current?.click()}
            disabled={analyzeMutation.isPending}
            className="!py-1 !px-2.5 text-[11px] bg-[var(--gl2)] hover:bg-[var(--gl)] text-[var(--tx)] border border-[var(--input-border)] flex items-center gap-1.5 rounded-lg"
            title="Upload reference video (.mp4/.mov) stored safely in workspace scratch storage"
          >
            {analyzeMutation.isPending ? <Loader2 size={12} className="animate-spin text-amber-500" /> : <Upload size={12} className="text-amber-600 dark:text-amber-400" />}
            <span>Upload Video</span>
          </Button>

          <Button
            variant="ghost"
            onClick={() => setShowUrlInput(prev => !prev)}
            className="!py-1 !px-2.5 text-[11px] bg-[var(--gl2)] hover:bg-[var(--gl)] text-[var(--tx)] border border-[var(--input-border)] flex items-center gap-1.5 rounded-lg"
            title="Paste YouTube link to extract viral shorts"
          >
            <LinkIcon size={12} className="text-red-500" />
            <span>YouTube URL</span>
          </Button>

          <Button
            variant="ghost"
            onClick={() => setShowLearnedRules(prev => !prev)}
            className={`!py-1 !px-2.5 text-[11px] border flex items-center gap-1.5 rounded-lg transition-colors ${
              showLearnedRules
                ? 'bg-cyan-500/20 border-cyan-500/60 text-cyan-700 dark:text-cyan-200'
                : 'bg-[var(--gl2)] hover:bg-[var(--gl)] text-[var(--tx)] border-[var(--input-border)]'
            }`}
            title="Reflexion Continuous Learning Memory (Mistakes Caught & Prevented)"
          >
            <Brain size={12} className="text-cyan-600 dark:text-cyan-400" />
            <span>Learned Rules</span>
            {learnedData?.total_rules ? (
              <span className="ml-0.5 px-1.5 py-0.2 rounded-md text-[9px] font-bold bg-cyan-500/20 text-cyan-700 dark:text-cyan-300 border border-cyan-500/30">
                {learnedData.total_rules}
              </span>
            ) : null}
          </Button>

          <Button
            variant="ghost"
            onClick={() => setShowHouseQuotas(prev => !prev)}
            className={`!py-1 !px-2.5 text-[11px] border flex items-center gap-1.5 rounded-lg transition-colors ${
              showHouseQuotas
                ? 'bg-amber-500/20 border-amber-500/60 text-amber-700 dark:text-amber-300'
                : 'bg-[var(--gl2)] hover:bg-[var(--gl)] text-[var(--tx)] border-[var(--input-border)]'
            }`}
            title="5-House Knowledge Quota Architecture"
          >
            <Layers size={12} className="text-amber-500" />
            <span>Brain Quota</span>
            {houseQuotasData?.data?.total_records !== undefined && (
              <span className="ml-0.5 px-1.5 py-0.2 rounded-md text-[9px] font-bold bg-amber-500/20 text-amber-700 dark:text-amber-300 border border-amber-500/30">
                {houseQuotasData.data.total_records.toLocaleString()}
              </span>
            )}
          </Button>

          {jobId && (
            <Button
              variant="ghost"
              onClick={handleDeconstructCurrentJob}
              disabled={analyzeMutation.isPending}
              className="!py-1 !px-2.5 text-[11px] bg-[var(--gl2)] hover:bg-[var(--gl)] text-[var(--tx)] border border-[var(--input-border)] flex items-center gap-1.5 rounded-lg"
              title="Deconstruct the current active job's video pacing and speech telemetry"
            >
              <Film size={12} className="text-blue-600 dark:text-blue-400" />
              <span>Deconstruct Job</span>
            </Button>
          )}

          {jobId && latestUndoVersion && (
            <Button
              variant="ghost"
              onClick={async () => {
                if (!jobId || rollbackMutation.isPending) return;
                setStatusMsg(`Rolling back Job #${jobId} to v${latestUndoVersion.version}...`);
                try {
                  const res = await rollbackMutation.mutateAsync({
                    jobId,
                    version: latestUndoVersion.version,
                    reRender: true,
                  });
                  if (res?.video_url && onVideoUpdated) {
                    onVideoUpdated(res.video_url);
                  }
                  setMessages((prev) => [
                    ...prev,
                    {
                      id: `undo-${Date.now()}`,
                      role: 'director',
                      content: `Reverted timeline to snapshot v${latestUndoVersion.version} (${latestUndoVersion.action_label}).`,
                      videoUrl: res?.video_url,
                      timestamp: new Date(),
                    },
                  ]);
                } catch (err: any) {
                  setStatusMsg(`Rollback error: ${err?.message || 'failed'}`);
                } finally {
                  setTimeout(() => setStatusMsg(null), 2500);
                }
              }}
              disabled={rollbackMutation.isPending}
              className="!py-1 !px-2.5 text-[11px] bg-amber-500/15 hover:bg-amber-500/25 text-amber-700 dark:text-amber-300 border border-amber-500/40 flex items-center gap-1.5 rounded-lg"
              title={`Undo last Director edit -> snapshot v${latestUndoVersion.version}`}
            >
              {rollbackMutation.isPending ? (
                <Loader2 size={12} className="animate-spin text-amber-500" />
              ) : (
                <RotateCcw size={12} className="text-amber-500" />
              )}
              <span>Undo (v{latestUndoVersion.version})</span>
            </Button>
          )}
        </div>

        {videoContext && (
          <button
            type="button"
            onClick={() => setShowTranscript(prev => !prev)}
            className="text-[11px] text-[var(--mu)] hover:text-[var(--tx)] flex items-center gap-1 shrink-0 px-2 py-1 rounded-lg bg-[var(--gl2)] border border-[var(--input-border)] cursor-pointer"
          >
            <FileText size={11} className="text-emerald-600 dark:text-emerald-400" />
            <span>Telemetry</span>
            {showTranscript ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
          </button>
        )}
      </div>

      {/* YouTube URL Quick Clipper Bar */}
      {showUrlInput && (
        <div className="px-4 py-2 bg-[var(--gl)] border-b border-[var(--ln-subtle)] flex items-center gap-2 text-xs animate-in fade-in">
          <input
            type="url"
            value={ytUrl}
            onChange={(e) => setYtUrl(e.target.value)}
            autoCorrect="off"
            autoCapitalize="none"
            spellCheck={false}
            placeholder="Paste YouTube URL: https://youtube.com/watch?v=..."
            className="glass-input flex-1 px-2.5 py-1.5 text-xs font-mono"
            onKeyDown={(e) => {
              if (e.key === 'Enter' && ytUrl.trim()) {
                e.preventDefault();
                if (e.nativeEvent.isComposing || e.nativeEvent.keyCode === 229) return;
                handleSendMessage(`Extract top 3 viral shorts from this: ${ytUrl.trim()}`);
                setYtUrl('');
                setShowUrlInput(false);
              }
            }}
          />
          <Button
            onClick={() => {
              if (ytUrl.trim()) {
                handleSendMessage(`Extract top 3 viral shorts from this: ${ytUrl.trim()}`);
                setYtUrl('');
                setShowUrlInput(false);
              }
            }}
            disabled={!ytUrl.trim() || chatMutation.isPending}
            className="!py-1.5 !px-3 text-xs bg-red-600 hover:bg-red-500 text-white preserve-white rounded-lg flex items-center gap-1 font-semibold"
          >
            <Scissors size={12} />
            <span>Extract Shorts</span>
          </Button>
        </div>
      )}

      {/* Video Telemetry Dropdown */}
      {videoContext && showTranscript && (
        <div className="p-3 bg-[var(--gl)] border-b border-[var(--ln-subtle)] text-xs space-y-2 animate-in fade-in">
          <div className="grid grid-cols-4 gap-2 text-center">
            <div className="p-2 rounded-lg glass-subcard">
              <span className="block text-[10px] text-[var(--mu)] uppercase">Pacing</span>
              <span className="text-xs font-bold text-amber-600 dark:text-amber-400">{videoContext.pacing?.cuts_per_minute || 0} cuts/m</span>
            </div>
            <div className="p-2 rounded-lg glass-subcard">
              <span className="block text-[10px] text-[var(--mu)] uppercase">Avg Cut</span>
              <span className="text-xs font-bold text-blue-600 dark:text-blue-400">{videoContext.pacing?.avg_cut_interval || 0}s</span>
            </div>
            <div className="p-2 rounded-lg glass-subcard">
              <span className="block text-[10px] text-[var(--mu)] uppercase">Speech</span>
              <span className="text-xs font-bold text-emerald-600 dark:text-emerald-400">{videoContext.audio?.words_per_minute || 0} WPM</span>
            </div>
            <div className="p-2 rounded-lg glass-subcard">
              <span className="block text-[10px] text-[var(--mu)] uppercase">Dead Air</span>
              <span className="text-xs font-bold text-red-600 dark:text-red-400">{videoContext.audio?.total_silence_seconds || 0}s</span>
            </div>
          </div>

          {videoContext.full_text && (
            <div className="scroll-panel-stable p-2.5 rounded-lg bg-[var(--input-bg)] border border-[var(--ln-subtle)] max-h-24 text-[11px] text-[var(--tx)] leading-relaxed font-mono">
              <span className="text-[var(--mu)] font-bold block mb-1">TRANSCRIPTION:</span>
              "{videoContext.full_text}"
            </div>
          )}
        </div>
      )}

      {/* Status banner */}
      {statusMsg && (
        <div className="px-4 py-2 bg-blue-500/15 border-b border-blue-500/30 text-blue-700 dark:text-blue-300 text-xs flex items-center gap-2" role="status">
          <Loader2 size={13} className="animate-spin shrink-0" />
          <span>{statusMsg}</span>
        </div>
      )}

      {/* Learned Rules Panel (Reflexion RL) */}
      {showLearnedRules && (
        <div className="scroll-panel-stable p-3 bg-[var(--gl)] border-b border-[var(--ln-subtle)] text-xs space-y-2 animate-in fade-in max-h-60">
          <div className="flex items-center justify-between pb-1 border-b border-[var(--ln-subtle)]">
            <div className="flex items-center gap-1.5 text-cyan-700 dark:text-cyan-300 font-semibold text-[11px]">
              <Brain size={13} className="text-cyan-600 dark:text-cyan-400" />
              <span>Reflexion Memory: Active Learned Guardrails</span>
            </div>
            <span className="text-[10px] text-[var(--mu)] font-mono">
              {learnedData?.total_rules || 0} active rules
            </span>
          </div>

          {learnedData?.rules && learnedData.rules.length > 0 ? (
            <div className="space-y-1.5 pt-0.5">
              {learnedData.rules.map((rule, idx) => (
                <div key={idx} className="p-2 rounded-lg glass-subcard text-[11px]">
                  <div className="flex items-center justify-between gap-1 mb-1">
                    <span className="px-1.5 py-0.5 rounded text-[9px] uppercase font-bold bg-cyan-500/15 border border-cyan-500/35 text-cyan-700 dark:text-cyan-300">
                      #{rule.category}
                    </span>
                    <span className="text-[10px] text-amber-600 dark:text-amber-400 font-mono font-medium">
                      Caught {rule.occurrences}x
                    </span>
                  </div>
                  <p className="text-[var(--tx)] leading-snug">{rule.lesson}</p>
                  {rule.context_topic && (
                    <p className="text-[10px] text-[var(--mu)] mt-1 italic">
                      Topic context: {rule.context_topic}
                    </p>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <p className="text-[var(--mu)] text-[11px] italic py-1">
              No mistakes logged yet. Every user timeline edit or auto-critic catch is recorded and injected into future scripts.
            </p>
          )}
        </div>
      )}

      {/* 5-House Knowledge Quota Panel */}
      {showHouseQuotas && (() => {
        const totalRecs = houseQuotasData?.data?.total_records ?? 0;
        const targetTot = houseQuotasData?.data?.target_total ?? 0;
        const milestoneCap = houseQuotasData?.data?.current_milestone_cap ?? 0;
        const milestoneState = houseQuotasData?.data?.milestone_status ?? 'LOADING';

        return (
          <div className="p-3.5 bg-[var(--gl)] border-b border-[var(--ln-subtle)] text-xs space-y-2.5 max-h-72 overflow-y-auto animate-in fade-in">
            <div className="flex items-center justify-between flex-wrap gap-1 pb-1.5 border-b border-[var(--ln-subtle)]">
              <div className="flex items-center gap-1.5 font-bold text-amber-700 dark:text-amber-300 text-[11px] uppercase tracking-wider">
                <Layers size={13} className="text-amber-500" />
                <span>5-House Quota ({targetTot > 0 ? `${targetTot.toLocaleString()} Goal` : 'Live'})</span>
              </div>
              <span className="font-mono text-[10px] text-[var(--mu)]">
                {totalRecs.toLocaleString()} / {targetTot > 0 ? targetTot.toLocaleString() : '--'} ({targetTot > 0 ? ((totalRecs / targetTot) * 100).toFixed(2) : '0.00'}%) · Cap: {milestoneCap > 0 ? milestoneCap.toLocaleString() : '--'} ({milestoneState})
              </span>
            </div>

            <div className="space-y-2">
              {Object.entries(houseQuotasData?.data?.houses || {}).map(([houseKey, houseData]: [string, any]) => {
                const count = houseData?.count ?? 0;
                const target = houseData?.target ?? 0;
                const pct = target > 0 ? Math.min(100, (count / target) * 100) : 0;
                const isFull = houseData?.status === 'FULL' || (target > 0 && count >= target);
                const label = houseKey.replace(/^HOUSE_\d+_/, '').replace(/_/g, ' ');

                return (
                  <div key={houseKey} className="glass-subcard p-2 space-y-1">
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="font-semibold text-[var(--tx)] truncate">{label}</span>
                      <div className="flex items-center gap-1.5">
                        <span className="font-mono text-[10px] text-[var(--mu)]">
                          {count.toLocaleString()} / {target.toLocaleString()}
                        </span>
                        <span
                          className={`px-1.5 py-0.2 rounded text-[9px] font-bold border ${
                            isFull
                              ? 'bg-red-500/15 text-red-700 dark:text-red-300 border-red-500/40'
                              : 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/40'
                          }`}
                        >
                          {isFull ? 'FULL' : 'OPEN'}
                        </span>
                      </div>
                    </div>
                    <div className="w-full h-1.5 bg-[var(--ln-subtle)] rounded-sm overflow-hidden">
                      <div
                        className={`h-full rounded-sm transition-all duration-500 ${
                          isFull ? 'bg-amber-500' : 'bg-blue-600'
                        }`}
                        style={{ width: `${Math.max(pct, count > 0 ? 1.5 : 0)}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        );
      })()}

      {/* Unified U1-U8 Re-Cut Action Bar */}
      {jobId && (
        <div className="px-4 py-2 border-b border-[var(--ln-subtle)] bg-[var(--gl)] flex items-center justify-between gap-1.5 text-xs">
          <span className="text-[11px] font-semibold text-[var(--mu)] flex items-center gap-1 shrink-0">
            <Film size={12} className="text-amber-500" />
            <span>Re-Cut Style:</span>
          </span>
          <div className="flex items-center gap-1 overflow-x-auto no-scrollbar py-0.5">
            {UNIFIED_STYLES.filter((s) => s.id !== 'auto').map((g) => (
              <button
                key={g.id}
                type="button"
                onClick={() => handleRecutGenre(g.id)}
                disabled={isRecutting || recutMutation.isPending}
                className="px-2.5 py-0.5 rounded-md bg-[var(--gl2)] border border-[var(--input-border)] hover:border-amber-500/60 text-[var(--tx)] text-[10px] font-semibold transition-all flex items-center gap-1 shrink-0 cursor-pointer disabled:opacity-50"
                title={`Re-cut Job #${jobId} with ${g.label} editing physics`}
              >
                <span>{g.shortLabel}</span>
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Messages Scroll Area */}
      <div className="scroll-panel-stable flex-1 p-4 space-y-4">
        {messages.map((m) => {
          const isUser = m.role === 'user';
          return (
            <div key={m.id} className={`flex flex-col ${isUser ? 'items-end' : 'items-start'}`}>
              <div
                className={`max-w-[88%] rounded-2xl p-3.5 text-xs leading-relaxed ${
                  isUser
                    ? 'bg-blue-600 text-white preserve-white rounded-br-sm shadow-md'
                    : 'glass-panel rounded-bl-sm shadow-sm'
                }`}
              >
                {!isUser && (
                  <div className="flex items-center gap-1.5 mb-2 pb-1.5 border-b border-[var(--ln-subtle)] text-[10px] font-bold text-amber-600 dark:text-amber-400 uppercase tracking-wider">
                    <Clapperboard size={11} />
                    <span>Creative Director</span>
                  </div>
                )}

                <div className="whitespace-pre-wrap font-sans">{m.content}</div>

                {/* Executed Action Cards */}
                {m.executedActions && m.executedActions.length > 0 && (
                  <div className="mt-3 pt-2.5 border-t border-slate-800/80 space-y-2">
                    {m.executedActions.map((act: any, idx: number) => {
                      if (act.action === 'modify_timeline_beats') {
                        return (
                          <div 
                            key={idx}
                            className="p-2 rounded-lg bg-emerald-950/40 border border-emerald-500/40 flex items-center justify-between text-[11px] text-emerald-300"
                          >
                            <div className="flex items-center gap-1.5">
                              <CheckCircle2 size={13} className="text-emerald-400 shrink-0" />
                              <span>Timeline Updated: Beats #{act.modified_beats?.map((b: number) => b + 1).join(', ')} re-stitched</span>
                            </div>
                            {act.video_url && (
                              <button
                                onClick={() => onVideoUpdated?.(act.video_url)}
                                className="px-2 py-0.5 rounded bg-emerald-800/50 hover:bg-emerald-700/60 text-white font-medium text-[10px] flex items-center gap-1"
                              >
                                <Play size={10} />
                                Refresh Video
                              </button>
                            )}
                          </div>
                        );
                      }

                      if (act.action === 'clone_reference_style') {
                        return (
                          <div 
                            key={idx}
                            className="p-2 rounded-lg bg-blue-950/40 border border-blue-500/40 flex items-center justify-between text-[11px] text-blue-300"
                          >
                            <div className="flex items-center gap-1.5">
                              <Zap size={13} className="text-blue-400 shrink-0" />
                              <span>Created New Job #{act.new_job_id}</span>
                            </div>
                            <button
                              onClick={() => navigate(`/qc1/${act.new_job_id}`)}
                              className="px-2 py-0.5 rounded bg-blue-800/50 hover:bg-blue-700/60 text-white font-medium text-[10px]"
                            >
                              Open Job #{act.new_job_id}
                            </button>
                          </div>
                        );
                      }

                      if (act.action === 'edit_uploaded_video') {
                        return (
                          <div 
                            key={idx}
                            className="p-2 rounded-lg bg-amber-950/40 border border-amber-500/40 flex items-center justify-between text-[11px] text-amber-300"
                          >
                            <div className="flex items-center gap-1.5">
                              <Film size={13} className="text-amber-400 shrink-0" />
                              <span>Uploaded Video Processed</span>
                            </div>
                            {act.video_url && (
                              <a
                                href={act.video_url}
                                target="_blank"
                                rel="noreferrer"
                                className="px-2 py-0.5 rounded bg-amber-800/50 hover:bg-amber-700/60 text-white font-medium text-[10px]"
                              >
                                View Output
                              </a>
                            )}
                          </div>
                        );
                      }

                      if (act.action === 'slice_viral_shorts' || (act.shorts && act.shorts.length > 0)) {
                        const shortsList = act.shorts || [];
                        return (
                          <div 
                            key={idx}
                            className="p-3 rounded-xl bg-blue-950/40 border border-blue-500/40 space-y-3 text-blue-200 mt-2"
                          >
                            <div className="flex items-center justify-between border-b border-blue-500/30 pb-2">
                              <div className="flex items-center gap-2 font-bold text-blue-300 text-xs">
                                <Scissors size={14} className="text-blue-400 shrink-0" />
                                <span>{shortsList.length} Viral Shorts Extracted (9:16 Vertical · Karaoke Subtitles)</span>
                              </div>
                            </div>

                            <div className="space-y-3 pt-1">
                              {shortsList.map((sh: any, sIdx: number) => (
                                <div key={sIdx} className="p-2.5 rounded-lg bg-slate-950/80 border border-blue-500/30 space-y-2">
                                  <div className="flex items-center justify-between text-[11px]">
                                    <span className="font-bold text-white tracking-wide truncate max-w-[220px]">
                                      #{sh.id} · {sh.title}
                                    </span>
                                    <div className="flex items-center gap-1.5 font-mono text-[10px] text-blue-300">
                                      <span className="bg-blue-900/60 px-1.5 py-0.5 rounded border border-blue-600/40">{sh.duration}s</span>
                                      <span className="text-slate-400">{sh.start}s - {sh.end}s</span>
                                    </div>
                                  </div>

                                  {sh.hook_text && (
                                    <p className="text-[10px] text-slate-300 italic line-clamp-2 border-l-2 border-blue-400 pl-2">
                                      "{sh.hook_text}"
                                    </p>
                                  )}

                                  {sh.video_url && (
                                    <div className="relative rounded-lg overflow-hidden border border-slate-800 bg-black aspect-[9/16] max-h-[200px] mx-auto shadow-inner">
                                      <video
                                        src={sh.video_url}
                                        poster={sh.thumb_url}
                                        controls
                                        playsInline
                                        className="w-full h-full object-contain"
                                      />
                                    </div>
                                  )}

                                  <div className="flex items-center justify-end gap-2 pt-1">
                                    {sh.video_url && onVideoUpdated && (
                                      <button
                                        onClick={() => onVideoUpdated(sh.video_url)}
                                        className="px-2 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 text-[10px] flex items-center gap-1 font-medium transition-colors"
                                        title="Preview this short in QC1 player"
                                      >
                                        <Play size={10} />
                                        Preview in QC1
                                      </button>
                                    )}
                                    {sh.video_url && (
                                      <a
                                        href={sh.video_url}
                                        download={`viral_short_${sh.id}.mp4`}
                                        className="px-2.5 py-1 rounded bg-blue-600 hover:bg-blue-500 text-white font-medium text-[10px] flex items-center gap-1 transition-colors"
                                      >
                                        <Download size={10} />
                                        Download 9:16
                                      </a>
                                    )}
                                  </div>
                                </div>
                              ))}
                            </div>
                          </div>
                        );
                      }

                      return null;
                    })}
                  </div>
                )}

              </div>
              <span className="text-[9px] text-slate-500 mt-1 px-1">
                {m.timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
              </span>
            </div>
          );
        })}

        {chatMutation.isPending && (
          <div className="flex items-start gap-2 text-xs text-[var(--mu)] glass-subcard p-3 rounded-2xl w-fit">
            <Loader2 size={14} className="animate-spin text-amber-500" />
            <span>Director is analyzing timeline, re-rendering frames, and mixing audio...</span>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Quick Prompts Bar */}
      <div className="px-4 py-2.5 border-t border-[var(--ln-subtle)] bg-[var(--gl)]">
        <span className="text-[10px] uppercase font-bold text-[var(--mu)] block mb-1.5">Director Suggestions</span>
        <div className="flex items-center gap-1.5 overflow-x-auto pb-1 no-scrollbar">
          {quickPrompts.map((qp, idx) => (
            <button
              key={idx}
              onClick={() => handleSendMessage(qp)}
              disabled={chatMutation.isPending}
              className="glass-subcard text-[11px] px-2.5 py-1 whitespace-nowrap shrink-0 cursor-pointer"
            >
              {qp}
            </button>
          ))}
        </div>
      </div>

      {/* Input Form */}
      <div className="p-3.5 border-t border-[var(--ln-subtle)] bg-[var(--gl)]">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleSendMessage();
          }}
          className="relative flex items-center gap-2"
        >
          <textarea
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                if (e.nativeEvent.isComposing || e.nativeEvent.keyCode === 229) return;
                handleSendMessage();
              }
            }}
            placeholder="Instruct the director: 'Change Beat 3 to a radar map flyover', 'Cut dead air'..."
            rows={2}
            className="glass-input w-full text-xs p-2.5 pr-11 resize-none leading-relaxed"
          />

          <button
            type="submit"
            disabled={!prompt.trim() || chatMutation.isPending}
            className="absolute right-2.5 bottom-2.5 p-2 rounded-lg bg-amber-500 hover:bg-amber-400 disabled:opacity-30 disabled:hover:bg-amber-500 text-slate-950 transition-all font-semibold cursor-pointer"
            title="Execute Director Command"
          >
            {chatMutation.isPending ? (
              <Loader2 size={14} className="animate-spin" />
            ) : (
              <Send size={14} />
            )}
          </button>
        </form>
      </div>

    </div>
  );
}
