import React, { useState, useRef, useEffect, ChangeEvent } from 'react';
import { 
  X, 
  Send, 
  Upload, 
  Film, 
  Zap, 
  Loader2, 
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
import { Button, Meta } from './ui';
import { 
  useAnalyzeVideo, 
  useDirectorChat, 
  useLearnedRules,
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
  const [isRecutting, setIsRecutting] = useState(false);
  const [ytUrl, setYtUrl] = useState('');
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const analyzeMutation = useAnalyzeVideo();
  const chatMutation = useDirectorChat();
  const { data: learnedData } = useLearnedRules();
  const recutMutation = useRecutGenre();
  const { data: manifestHistoryData } = useManifestHistory(jobId);
  const rollbackMutation = useRollbackManifest();
  const historyVersions = manifestHistoryData?.versions || [];
  const latestUndoVersion = historyVersions.length > 0 ? historyVersions[historyVersions.length - 1] : null;

  const handleRecutGenre = async (targetGenre: string) => {
    if (!jobId || isRecutting) return;
    setIsRecutting(true);
    setStatusMsg(`Re-cutting job #${jobId} with style: ${targetGenre}...`);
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
          content: `**Job #${jobId} re-cut complete**\n\nStyle applied: \`${targetGenre}\`.\nTimeline re-rendered with updated pacing, visual grade, and audio ducking.`,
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
          content: `Error re-cutting job: ${err.message || err}`,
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
            ? `Director ready for **Job #${jobId}**. Ask in plain language to re-render beats, swap document styles, adjust pacing, or re-grade shots.`
            : `Director ready. Upload a reference or raw video to analyze its pacing and edit it, or enter your edit instructions.`,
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

    setStatusMsg(`Analyzing ${file.name}...`);
    try {
      const res = await analyzeMutation.mutateAsync({ file });
      setVideoContext(res);
      setStatusMsg(null);
      setMessages(prev => [
        ...prev,
        {
          id: String(Date.now()),
          role: 'director',
          content: `**Video analyzed**: \`${file.name}\`\n\n` +
            `- **Pacing**: ${res.pacing?.cuts_per_minute || 0} cuts/min (cut every ${res.pacing?.avg_cut_interval || 0}s)\n` +
            `- **Dialogue**: ${res.audio?.words_per_minute || 0} WPM (${res.audio?.total_words || 0} spoken words)\n` +
            `- **Dead air**: ${res.audio?.total_silence_seconds || 0}s silence detected\n` +
            `- **Dimensions**: ${res.dimensions?.width}x${res.dimensions?.height} (${res.dimensions?.aspect_ratio})`,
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
    setStatusMsg(`Analyzing job #${jobId} video...`);
    try {
      const res = await analyzeMutation.mutateAsync({ jobId });
      setVideoContext(res);
      setStatusMsg(null);
      setMessages(prev => [
        ...prev,
        {
          id: String(Date.now()),
          role: 'director',
          content: `**Job #${jobId} storyboard analyzed**\n\n` +
            `- **Pacing**: ${res.pacing?.cuts_per_minute || 0} cuts/min (avg cut ${res.pacing?.avg_cut_interval || 0}s)\n` +
            `- **Rhythm**: ${res.pacing?.cuts_count ?? 0} cuts across ${res.duration ?? 0}s (${res.dimensions?.aspect_ratio || '9:16'})\n` +
            `- **Narration**: ${res.audio?.words_per_minute || 0} WPM (${res.audio?.total_words || 0} words)\n` +
            `What edits should I apply?`,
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
        ? `\n\n---\n**Saved to learned rules:** \`${res.learned_memory.lesson || text}\``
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
          content: `Error running instruction: ${err.message || err}`,
          timestamp: new Date()
        }
      ]);
    }
  };

  const quickPrompts = jobId ? [
    "Extract top 3 shorts from this",
    "Change beat 3 to radar map flyover with headline Target detected",
    "Switch beat 5 to grade teal_split",
    "Tighten timeline cuts",
    "Swap beat 7 to declassified dossier with yellow highlighter"
  ] : [
    "Extract top 3 shorts from this video",
    "Match this pacing in a video about CIA Project Azorian",
    "Cut dead air pauses and burn yellow subtitles",
    "Apply 35mm hard black-and-white film grade"
  ];

  return (
    <div className="light-adapt-surface fixed inset-y-0 right-0 z-50 w-full sm:w-[500px] md:w-[560px] bg-[var(--gl)] border-l border-[var(--ln)] flex flex-col animate-in slide-in-from-right duration-150 text-[var(--tx)]">
      
      {/* Top Header with compact Model select */}
      <div className="px-4 py-3 border-b border-[var(--ln-subtle)] flex items-center justify-between gap-2 bg-[var(--gl)]">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h2 className="text-[15px] font-medium text-[var(--tx)]">Director</h2>
            {jobId && (
              <span className="text-xs font-mono px-1.5 py-0.5 rounded bg-[var(--gl2)] border border-[var(--ln)] text-[var(--mu)]">
                Job #{jobId}
              </span>
            )}
          </div>
          <p className="text-xs text-[var(--mu)] truncate">Timeline edits and video analysis</p>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <label htmlFor="director-engine-select" className="visually-hidden-input">
            Model engine
          </label>
          <select
            id="director-engine-select"
            value={engineMode}
            onChange={(e) => setEngineMode(e.target.value as any)}
            className="glass-input h-7 px-2 text-xs"
            title="Select Director model routing mode"
          >
            <option value="auto">Auto (free)</option>
            <option value="offline_spark">Local Spark CPU</option>
            <option value="antigravity_agent">Director skills</option>
            <option value="openrouter_free">OpenRouter :free</option>
            <option value="cloud">Cloud (Gemini / Kimi)</option>
          </select>

          <button 
            type="button"
            onClick={onClose}
            aria-label="Close director drawer"
            title="Close director drawer"
            className="w-7 h-7 grid place-items-center text-[var(--mu)] hover:text-[var(--tx)] rounded-md hover:bg-[var(--gl2)] transition-colors cursor-pointer"
          >
            <X size={16} />
          </button>
        </div>
      </div>

      {/* Compact Tools Bar */}
      <div className="px-4 py-2 border-b border-[var(--ln-subtle)] bg-[var(--gl)] flex items-center justify-between gap-2 text-xs">
        <input 
          type="file"
          ref={fileInputRef}
          onChange={handleFileUpload}
          accept="video/mp4,video/quicktime,video/webm"
          className="hidden"
        />

        <div className="flex items-center gap-1.5 overflow-x-auto py-0.5">
          <Button
            type="button"
            variant="secondary"
            onClick={() => fileInputRef.current?.click()}
            disabled={analyzeMutation.isPending}
            className="!h-7 !px-2.5 !text-xs"
            title="Upload reference video (.mp4 or .mov) to scratch storage"
          >
            {analyzeMutation.isPending ? <Loader2 size={12} className="animate-spin text-[var(--mu)]" /> : <Upload size={12} className="text-[var(--mu)]" />}
            <span>Upload video</span>
          </Button>

          <Button
            type="button"
            variant="secondary"
            onClick={() => setShowUrlInput(prev => !prev)}
            className={`!h-7 !px-2.5 !text-xs ${
              showUrlInput ? '!border-[var(--ac)] !bg-[var(--ac-soft)]' : ''
            }`}
            title="Paste YouTube link to extract shorts"
          >
            <LinkIcon size={12} className="text-[var(--mu)]" />
            <span>YouTube URL</span>
          </Button>

          <Button
            type="button"
            variant="secondary"
            onClick={() => setShowLearnedRules(prev => !prev)}
            className={`!h-7 !px-2.5 !text-xs ${
              showLearnedRules ? '!border-[var(--ac)] !bg-[var(--ac-soft)]' : ''
            }`}
            title="Learned rules from timeline edits and reviews"
          >
            <Brain size={12} className="text-[var(--mu)]" />
            <span>Rules</span>
            {learnedData?.total_rules ? (
              <span className="ml-0.5 font-mono text-[11px] text-[var(--mu)]">
                {learnedData.total_rules}
              </span>
            ) : null}
          </Button>

          {jobId && (
            <Button
              type="button"
              variant="secondary"
              onClick={handleDeconstructCurrentJob}
              disabled={analyzeMutation.isPending}
              className="!h-7 !px-2.5 !text-xs"
              title="Analyze the current job's video pacing and speech metrics"
            >
              <Film size={12} className="text-[var(--mu)]" />
              <span>Analyze</span>
            </Button>
          )}

          {jobId && latestUndoVersion && (
            <Button
              type="button"
              variant="secondary"
              onClick={async () => {
                if (!jobId || rollbackMutation.isPending) return;
                setStatusMsg(`Rolling back job #${jobId} to v${latestUndoVersion.version}...`);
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
              className="!h-7 !px-2.5 !text-xs"
              title={`Undo last edit (snapshot v${latestUndoVersion.version})`}
            >
              {rollbackMutation.isPending ? (
                <Loader2 size={12} className="animate-spin text-[var(--mu)]" />
              ) : (
                <RotateCcw size={12} className="text-[var(--mu)]" />
              )}
              <span>Undo (v{latestUndoVersion.version})</span>
            </Button>
          )}
        </div>

        {videoContext && (
          <button
            type="button"
            onClick={() => setShowTranscript(prev => !prev)}
            className="text-xs text-[var(--mu)] hover:text-[var(--tx)] flex items-center gap-1 shrink-0 px-2 h-7 rounded-md bg-[var(--gl2)] border border-[var(--input-border)] transition-colors cursor-pointer"
          >
            <FileText size={12} className="text-[var(--mu)]" />
            <span>Metrics</span>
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
            type="button"
            variant="primary"
            onClick={() => {
              if (ytUrl.trim()) {
                handleSendMessage(`Extract top 3 viral shorts from this: ${ytUrl.trim()}`);
                setYtUrl('');
                setShowUrlInput(false);
              }
            }}
            disabled={!ytUrl.trim() || chatMutation.isPending}
            className="!h-7 !px-2.5 !text-xs preserve-white"
          >
            <Scissors size={12} />
            <span>Extract shorts</span>
          </Button>
        </div>
      )}

      {/* Video Telemetry Dropdown */}
      {videoContext && showTranscript && (
        <div className="p-3 bg-[var(--gl)] border-b border-[var(--ln-subtle)] text-xs space-y-2 animate-in fade-in">
          <div className="grid grid-cols-4 gap-2 text-center">
            <div className="p-2 rounded-md glass-subcard">
              <span className="block text-[11px] text-[var(--mu)]">Pacing</span>
              <span className="timecode text-xs font-medium text-[var(--tx)]">{videoContext.pacing?.cuts_per_minute || 0} cuts/m</span>
            </div>
            <div className="p-2 rounded-md glass-subcard">
              <span className="block text-[11px] text-[var(--mu)]">Avg cut</span>
              <span className="timecode text-xs font-medium text-[var(--tx)]">{videoContext.pacing?.avg_cut_interval || 0}s</span>
            </div>
            <div className="p-2 rounded-md glass-subcard">
              <span className="block text-[11px] text-[var(--mu)]">Speech</span>
              <span className="timecode text-xs font-medium text-[var(--tx)]">{videoContext.audio?.words_per_minute || 0} WPM</span>
            </div>
            <div className="p-2 rounded-md glass-subcard">
              <span className="block text-[11px] text-[var(--mu)]">Dead air</span>
              <span className="timecode text-xs font-medium text-[var(--tx)]">{videoContext.audio?.total_silence_seconds || 0}s</span>
            </div>
          </div>

          {videoContext.full_text && (
            <div className="scroll-panel-stable p-2.5 rounded-md bg-[var(--input-bg)] border border-[var(--ln-subtle)] max-h-24 text-xs text-[var(--tx)] leading-relaxed font-mono">
              <span className="text-[var(--mu)] font-sans font-medium block mb-1">Transcript</span>
              "{videoContext.full_text}"
            </div>
          )}
        </div>
      )}

      {/* Status banner */}
      {statusMsg && (
        <div className="px-4 py-2 bg-[var(--gl2)] border-b border-[var(--ln-subtle)] text-[var(--tx)] text-xs flex items-center gap-2" role="status">
          <Loader2 size={13} className="animate-spin shrink-0 text-[var(--mu)]" />
          <span>{statusMsg}</span>
        </div>
      )}

      {/* Learned Rules Panel */}
      {showLearnedRules && (
        <div className="scroll-panel-stable p-3 bg-[var(--gl)] border-b border-[var(--ln-subtle)] text-xs space-y-2 animate-in fade-in max-h-60">
          <div className="flex items-center justify-between pb-1.5 border-b border-[var(--ln-subtle)]">
            <span className="text-[var(--tx)] font-medium text-xs">
              Learned rules
            </span>
            <span className="text-xs text-[var(--mu)] font-mono">
              {learnedData?.total_rules || 0} active
            </span>
          </div>

          {learnedData?.rules && learnedData.rules.length > 0 ? (
            <div className="space-y-1.5 pt-0.5">
              {learnedData.rules.map((rule, idx) => (
                <div key={idx} className="p-2.5 rounded-md glass-subcard text-xs">
                  <div className="flex items-center justify-between gap-1 mb-1">
                    <span className="px-1.5 py-0.5 rounded text-[11px] font-mono bg-[var(--input-bg)] text-[var(--mu)]">
                      #{rule.category}
                    </span>
                    <span className="text-[11px] text-[var(--mu)] font-mono">
                      Caught {rule.occurrences}x
                    </span>
                  </div>
                  <p className="text-[var(--tx)] leading-snug">{rule.lesson}</p>
                  {rule.context_topic && (
                    <p className="text-[11px] text-[var(--mu)] mt-1">
                      Topic: {rule.context_topic}
                    </p>
                  )}
                </div>
              ))}
            </div>
          ) : (
            <p className="text-[var(--mu)] text-xs py-1">
              No rules saved yet. Timeline edits and review notes are recorded here for future renders.
            </p>
          )}
        </div>
      )}

      {/* Unified U1-U8 Re-Cut Action Bar */}
      {jobId && (
        <div className="px-4 py-2 border-b border-[var(--ln-subtle)] bg-[var(--gl)] flex items-center justify-between gap-2 text-xs">
          <span className="text-xs font-medium text-[var(--mu)] shrink-0">
            Re-cut style
          </span>
          <div className="flex items-center gap-1 overflow-x-auto no-scrollbar py-0.5">
            {UNIFIED_STYLES.filter((s) => s.id !== 'auto').map((g) => (
              <button
                key={g.id}
                type="button"
                onClick={() => handleRecutGenre(g.id)}
                disabled={isRecutting || recutMutation.isPending}
                className="px-2.5 py-1 rounded-md bg-[var(--gl2)] border border-[var(--input-border)] hover:border-[var(--ac)] text-[var(--tx)] text-xs font-medium transition-colors duration-100 flex items-center gap-1 shrink-0 cursor-pointer disabled:opacity-50"
                title={`Re-cut job #${jobId} with ${g.shortLabel} pacing`}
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
                className={`max-w-[88%] rounded-lg p-3.5 text-[13px] leading-relaxed ${
                  isUser
                    ? 'bg-[var(--gl2)] text-[var(--tx)] border border-[var(--ln)]'
                    : 'glass-panel'
                }`}
              >
                {!isUser && (
                  <div className="mb-2 pb-1.5 border-b border-[var(--ln-subtle)] text-xs font-medium text-[var(--mu)]">
                    Director
                  </div>
                )}

                <div className="whitespace-pre-wrap font-sans">{m.content}</div>

                {/* Executed Action Cards */}
                {m.executedActions && m.executedActions.length > 0 && (
                  <div className="mt-3 pt-2.5 border-t border-[var(--ln-subtle)] space-y-2">
                    {m.executedActions.map((act: any, idx: number) => {
                      if (act.action === 'modify_timeline_beats') {
                        return (
                          <div 
                            key={idx}
                            className="p-2.5 rounded-md glass-subcard flex items-center justify-between gap-2 text-xs"
                          >
                            <div className="flex items-center gap-2 text-[var(--tx)]">
                              <span className="tally" data-state="ok" aria-hidden="true" />
                              <span>
                                Timeline updated: beats #{act.modified_beats?.map((b: number) => b + 1).join(', ')} re-stitched
                              </span>
                            </div>
                            {act.video_url && (
                              <button
                                type="button"
                                onClick={() => onVideoUpdated?.(act.video_url)}
                                className="px-2.5 h-7 rounded-md bg-[var(--input-bg)] border border-[var(--input-border)] hover:border-[var(--ac)] text-[var(--tx)] font-medium text-xs flex items-center gap-1 transition-colors duration-100 cursor-pointer shrink-0"
                              >
                                <Play size={10} />
                                <span>Refresh video</span>
                              </button>
                            )}
                          </div>
                        );
                      }

                      if (act.action === 'clone_reference_style') {
                        return (
                          <div 
                            key={idx}
                            className="p-2.5 rounded-md glass-subcard flex items-center justify-between gap-2 text-xs"
                          >
                            <div className="flex items-center gap-2 text-[var(--tx)]">
                              <Zap size={13} className="text-[var(--mu)] shrink-0" />
                              <span>Created job #{act.new_job_id}</span>
                            </div>
                            <button
                              type="button"
                              onClick={() => navigate(`/review/${act.new_job_id}`)}
                              className="px-2.5 h-7 rounded-md bg-[var(--ac)] hover:bg-[var(--ac2)] text-white preserve-white font-medium text-xs transition-colors duration-100 cursor-pointer shrink-0"
                            >
                              Open job #{act.new_job_id}
                            </button>
                          </div>
                        );
                      }

                      if (act.action === 'edit_uploaded_video') {
                        return (
                          <div 
                            key={idx}
                            className="p-2.5 rounded-md glass-subcard flex items-center justify-between gap-2 text-xs"
                          >
                            <div className="flex items-center gap-2 text-[var(--tx)]">
                              <span className="tally" data-state="ok" aria-hidden="true" />
                              <span>Uploaded video processed</span>
                            </div>
                            {act.video_url && (
                              <a
                                href={act.video_url}
                                target="_blank"
                                rel="noreferrer"
                                className="px-2.5 h-7 rounded-md bg-[var(--input-bg)] border border-[var(--input-border)] hover:border-[var(--ac)] text-[var(--tx)] font-medium text-xs inline-flex items-center transition-colors duration-100 shrink-0"
                              >
                                View output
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
                            className="p-3 rounded-md glass-subcard space-y-3 mt-2"
                          >
                            <div className="flex items-center justify-between border-b border-[var(--ln-subtle)] pb-2">
                              <div className="flex items-center gap-2">
                                <Scissors size={13} className="text-[var(--mu)] shrink-0" />
                                <Meta
                                  className="text-xs font-medium text-[var(--tx)]"
                                  items={[
                                    `${shortsList.length} shorts extracted`,
                                    <span className="text-[var(--mu)] font-normal">9:16 vertical</span>,
                                    <span className="text-[var(--mu)] font-normal">Karaoke captions</span>
                                  ]}
                                />
                              </div>
                            </div>

                            <div className="divide-y divide-[var(--ln-subtle)]">
                              {shortsList.map((sh: any, sIdx: number) => (
                                <div key={sIdx} className="py-2.5 first:pt-0.5 last:pb-0 space-y-2">
                                  <div className="flex items-center justify-between gap-2 text-xs">
                                    <Meta
                                      className="font-medium text-[var(--tx)] truncate max-w-[220px]"
                                      items={[
                                        <span className="font-mono text-[var(--mu)]">#{sh.id}</span>,
                                        sh.title
                                      ]}
                                    />
                                    <Meta
                                      className="timecode text-[11px] text-[var(--mu)] shrink-0"
                                      items={[
                                        `${sh.duration}s`,
                                        `${sh.start}s–${sh.end}s`
                                      ]}
                                    />
                                  </div>

                                  {sh.hook_text && (
                                    <p className="text-xs text-[var(--mu)] line-clamp-2 border-l-2 border-[var(--ln)] pl-2">
                                      "{sh.hook_text}"
                                    </p>
                                  )}

                                  {sh.video_url && (
                                    <div className="relative rounded-md overflow-hidden border border-[var(--ln)] bg-black aspect-[9/16] max-h-[200px] mx-auto">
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
                                        type="button"
                                        onClick={() => onVideoUpdated(sh.video_url)}
                                        className="px-2.5 h-7 rounded-md bg-[var(--input-bg)] border border-[var(--input-border)] hover:border-[var(--ac)] text-[var(--tx)] text-xs flex items-center gap-1 font-medium transition-colors duration-100 cursor-pointer"
                                        title="Preview this short on the review page"
                                      >
                                        <Play size={10} />
                                        <span>Preview in review</span>
                                      </button>
                                    )}
                                    {sh.video_url && (
                                      <a
                                        href={sh.video_url}
                                        download={`viral_short_${sh.id}.mp4`}
                                        className="px-2.5 h-7 rounded-md bg-[var(--ac)] hover:bg-[var(--ac2)] text-white preserve-white font-medium text-xs flex items-center gap-1 transition-colors duration-100"
                                      >
                                        <Download size={10} />
                                        <span>Download 9:16</span>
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
              <span className="timecode text-[11px] text-[var(--faint)] mt-1 px-1">
                {m.timestamp.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
              </span>
            </div>
          );
        })}

        {chatMutation.isPending && (
          <div className="flex items-center gap-2 text-xs text-[var(--mu)] glass-subcard p-3 rounded-lg w-fit">
            <Loader2 size={14} className="animate-spin text-[var(--mu)]" />
            <span>Analyzing timeline, rendering frames, and mixing audio...</span>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Quick Prompts Bar */}
      <div className="px-4 py-2.5 border-t border-[var(--ln-subtle)] bg-[var(--gl)]">
        <span className="text-xs font-medium text-[var(--mu)] block mb-1.5">Suggestions</span>
        <div className="flex items-center gap-1.5 overflow-x-auto pb-1 no-scrollbar">
          {quickPrompts.map((qp, idx) => (
            <button
              key={idx}
              type="button"
              onClick={() => handleSendMessage(qp)}
              disabled={chatMutation.isPending}
              className="glass-subcard text-xs px-2.5 py-1 whitespace-nowrap shrink-0 cursor-pointer"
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
            placeholder="Instruct the director: 'Change beat 3 to a radar map flyover', 'Cut dead air'..."
            rows={2}
            className="glass-input w-full text-[13px] p-2.5 pr-11 resize-none leading-relaxed"
          />

          <button
            type="submit"
            disabled={!prompt.trim() || chatMutation.isPending}
            aria-label="Send director command"
            title="Send director command"
            className="absolute right-2.5 bottom-2.5 w-7 h-7 grid place-items-center rounded-md bg-[var(--ac)] hover:bg-[var(--ac2)] disabled:opacity-30 text-white preserve-white transition-colors duration-100 cursor-pointer"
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
