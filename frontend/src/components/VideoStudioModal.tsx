import { useState, useEffect, useRef } from 'react';
import { X, Eye, EyeOff, Plus, Minus, Loader2, Check } from 'lucide-react';
import { Button, Badge, Meta, useDialogLightDismissFallback } from './ui';
import SafeZoneOverlay from './SafeZoneOverlay';
import { useRegenerateAudio } from '../api/client';

interface VideoStudioModalProps {
  isOpen: boolean;
  onClose: () => void;
  job: any;
}

export default function VideoStudioModal({ isOpen, onClose, job }: VideoStudioModalProps) {
  const [showSafeZone, setShowSafeZone] = useState(true);
  const [localScenes, setLocalScenes] = useState<any[]>([]);
  const [isApplying, setIsApplying] = useState(false);
  const [applyStatus, setApplyStatus] = useState<string | null>(null);
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  useDialogLightDismissFallback(dialogRef, isOpen);

  const regenerateMutation = useRegenerateAudio();

  const jobNiche = job?.niche || 'Video Project';
  const videoAsset = job?.assets?.find((a: any) => a.type === 'VIDEO' || a.type === 'video');
  const jobMeta = videoAsset?.metadata || {};
  const videoUrl = jobMeta.video_url || (videoAsset?.path ? `/output/${videoAsset.path.split(/[\\/]/).pop()}` : null);
  const scenes = jobMeta.scenes || [];
  const hookText = jobMeta.script?.hook || `The truth about ${jobNiche}`;

  useEffect(() => {
    if (scenes.length > 0) {
      setLocalScenes(scenes);
    }
  }, [job]);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (isOpen && !dialog.open) {
      dialog.showModal();
    } else if (!isOpen && dialog.open) {
      dialog.close();
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const handleDurationDelta = (idx: number, delta: number) => {
    setLocalScenes(prev => {
      const copy = [...prev];
      const cur = Number(copy[idx]?.duration || 1.5);
      const next = Math.max(0.8, Math.min(6.0, Math.round((cur + delta) * 10) / 10));
      copy[idx] = { ...copy[idx], duration: next };
      return copy;
    });
  };

  const handleGradeChange = (idx: number, grade: string) => {
    setLocalScenes(prev => {
      const copy = [...prev];
      copy[idx] = { ...copy[idx], grade };
      return copy;
    });
  };

  const handleSfxChange = (idx: number, sfx: string) => {
    setLocalScenes(prev => {
      const copy = [...prev];
      copy[idx] = { ...copy[idx], sfx };
      return copy;
    });
  };

  const totalCalculatedDur = localScenes.reduce((acc, s) => acc + (Number(s.duration) || 1.5), 0);

  return (
    <dialog
      ref={dialogRef}
      {...({ closedby: 'any' } as any)}
      aria-labelledby="studio-modal-title"
      onClose={onClose}
      className="m-auto p-0 bg-transparent border-0 w-[calc(100%-2rem)] max-w-5xl max-h-[92vh] overflow-visible"
    >
      <div className="glass-panel light-adapt-surface w-full max-h-[92vh] flex flex-col overflow-hidden">
        {/* Header */}
        <div className="px-5 py-3.5 border-b border-[var(--ln)] flex items-center justify-between bg-[var(--gl)] shrink-0">
          <div className="min-w-0">
            <h1
              id="studio-modal-title"
              className="font-medium text-[var(--tx)] text-[15px] flex items-center gap-2 flex-wrap"
            >
              <span>Shot inspector: {jobNiche}</span>
              <Badge variant="success">Shot locked</Badge>
            </h1>
            <div className="text-xs text-[var(--mu)] mt-0.5">
              Frame composition, cut durations, color grade, and SFX cues
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => setShowSafeZone(!showSafeZone)}
              className={`flex items-center gap-1.5 px-3 h-8 rounded-md text-xs font-medium border transition-colors duration-100 cursor-pointer ${
                showSafeZone
                  ? 'bg-[var(--ac-soft)] text-[var(--tx)] border-[var(--ac)]'
                  : 'bg-[var(--gl2)] text-[var(--mu)] border-[var(--input-border)] hover:text-[var(--tx)]'
              }`}
            >
              {showSafeZone ? <Eye size={14} /> : <EyeOff size={14} />}
              <span>{showSafeZone ? 'Hide safe zone' : 'Show safe zone'}</span>
            </button>

            <button
              type="button"
              onClick={() => dialogRef.current?.close()}
              aria-label="Close shot inspector"
              className="w-8 h-8 grid place-items-center rounded-md text-[var(--mu)] hover:text-[var(--tx)] hover:bg-[var(--gl2)] transition-colors duration-100 cursor-pointer"
            >
              <X size={16} />
            </button>
          </div>
        </div>

        {/* Studio content */}
        <div className="flex-1 overflow-y-auto p-6 flex flex-col lg:flex-row items-center lg:items-start justify-center gap-8 bg-[var(--gl)]">
          {/* Preview monitor (16:9 or 9:16) */}
          <div className="flex flex-col items-center shrink-0 sticky top-0">
            {(() => {
              const isWidescreen =
                job?.config?.format === '16:9' || (job?.config as any)?.aspect_ratio === '16:9';
              return (
                <>
                  {isWidescreen ? (
                    <div className="relative w-full max-w-[460px] aspect-video rounded-lg p-1.5 bg-[var(--slab)] border border-white/10 flex items-center justify-center overflow-hidden">
                      <div className="relative w-full h-full rounded-md overflow-hidden bg-black flex items-center justify-center">
                        {videoUrl ? (
                          <video
                            controls
                            playsInline
                            autoPlay
                            loop
                            src={videoUrl}
                            className="w-full h-full object-contain"
                          />
                        ) : (
                          <div className="text-center p-6 text-[var(--mu)] text-xs">
                            Rendering 16:9 video sequence...
                          </div>
                        )}
                      </div>
                    </div>
                  ) : (
                    <div className="relative w-[280px] h-[498px] rounded-lg p-1.5 bg-[var(--slab)] border border-white/10 flex items-center justify-center overflow-hidden">
                      <div className="relative w-full h-full rounded-md overflow-hidden bg-black flex items-center justify-center">
                        {videoUrl ? (
                          <video
                            controls
                            playsInline
                            autoPlay
                            loop
                            src={videoUrl}
                            className="w-full h-full object-cover"
                          />
                        ) : (
                          <div className="text-center p-6 text-[var(--mu)] text-xs">
                            Rendering video sequence...
                          </div>
                        )}

                        <SafeZoneOverlay visible={showSafeZone} caption={hookText} />
                      </div>
                    </div>
                  )}

                  <div className="flex items-center justify-between w-full mt-2.5 text-xs text-[var(--mu)] px-1 timecode">
                    <Meta
                      items={[
                        isWidescreen ? '1920×1080' : '1080×1920',
                        isWidescreen ? '16:9' : '9:16'
                      ]}
                    />
                    <span className="text-[var(--tx)]">{totalCalculatedDur.toFixed(1)}s total</span>
                  </div>
                </>
              );
            })()}
          </div>

          {/* Sequence shots breakdown & controls */}
          <div className="flex-1 w-full min-w-0 space-y-3">
            <div className="flex items-center justify-between pb-2.5 border-b border-[var(--ln)]">
              <div>
                <h2 className="text-[14px] font-medium text-[var(--tx)]">Shot timeline</h2>
                <p className="text-xs text-[var(--mu)]">
                  Adjust cut duration, color grade, and SFX cue per beat
                </p>
              </div>
              <Badge variant="info">
                <span className="timecode">{localScenes.length}</span> beats
              </Badge>
            </div>

            <div className="scroll-panel-stable space-y-2 max-h-[58vh] pr-1">
              {localScenes.map((sc: any, idx: number) => {
                return (
                  <div key={idx} className="glass-subcard p-3 space-y-2">
                    <div className="flex items-center justify-between gap-3">
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="timecode text-xs text-[var(--mu)] w-5 shrink-0">
                          {String(idx + 1).padStart(2, '0')}
                        </span>
                        <span className="text-[13px] font-medium text-[var(--tx)] truncate">
                          {sc.badge || `Beat ${idx + 1}`}
                        </span>
                      </div>

                      {/* Duration stepper */}
                      <div className="flex items-center gap-1.5 shrink-0">
                        <span className="text-xs text-[var(--mu)] mr-0.5">Duration</span>
                        <button
                          type="button"
                          onClick={() => handleDurationDelta(idx, -0.5)}
                          aria-label={`Shorten beat ${idx + 1} by 0.5 seconds`}
                          title="Shorten cut by 0.5s"
                          className="w-7 h-7 grid place-items-center rounded-md bg-[var(--input-bg)] border border-[var(--input-border)] hover:border-[var(--ac)] text-[var(--tx)] transition-colors duration-100 cursor-pointer"
                        >
                          <Minus size={12} />
                        </button>
                        <span className="text-xs timecode font-medium text-[var(--tx)] w-10 text-center">
                          {(Number(sc.duration) || 1.5).toFixed(1)}s
                        </span>
                        <button
                          type="button"
                          onClick={() => handleDurationDelta(idx, 0.5)}
                          aria-label={`Extend beat ${idx + 1} by 0.5 seconds`}
                          title="Extend cut by 0.5s"
                          className="w-7 h-7 grid place-items-center rounded-md bg-[var(--input-bg)] border border-[var(--input-border)] hover:border-[var(--ac)] text-[var(--tx)] transition-colors duration-100 cursor-pointer"
                        >
                          <Plus size={12} />
                        </button>
                      </div>
                    </div>

                    <p className="text-[13px] text-[var(--tx)] line-clamp-2 leading-snug">
                      {sc.text || sc.prompt || 'Visual beat'}
                    </p>

                    {/* Color grade & SFX selectors */}
                    <div className="flex items-center flex-wrap gap-3 pt-1 text-xs">
                      <label className="flex items-center gap-1.5">
                        <span className="text-[var(--mu)]">Grade</span>
                        <select
                          value={sc.grade || 'hard_bw'}
                          onChange={(e) => handleGradeChange(idx, e.target.value)}
                          className="glass-input px-2 py-1 text-xs cursor-pointer"
                        >
                          <option value="hard_bw">Hard B&amp;W</option>
                          <option value="teal_split">Teal split</option>
                          <option value="amber">Amber</option>
                          <option value="natural">Natural</option>
                        </select>
                      </label>

                      <label className="flex items-center gap-1.5">
                        <span className="text-[var(--mu)]">SFX</span>
                        <select
                          value={sc.sfx || 'whoosh.wav'}
                          onChange={(e) => handleSfxChange(idx, e.target.value)}
                          className="glass-input px-2 py-1 text-xs cursor-pointer"
                        >
                          <option value="whoosh.wav">Whoosh</option>
                          <option value="thud.wav">Thud</option>
                          <option value="click.wav">Click</option>
                          <option value="riser.wav">Riser</option>
                        </select>
                      </label>
                    </div>
                  </div>
                );
              })}
            </div>

            <div className="pt-3 flex items-center justify-between gap-2 border-t border-[var(--ln)]">
              <div className="text-xs text-[var(--mu)]" role="status">
                {applyStatus && (
                  <span
                    className={
                      applyStatus.startsWith('Error:')
                        ? 'text-[var(--er)] font-medium'
                        : 'text-[var(--ok)] font-medium'
                    }
                  >
                    {applyStatus}
                  </span>
                )}
              </div>
              <div className="flex items-center gap-2">
                <Button onClick={onClose} variant="ghost">
                  Close
                </Button>
                <Button
                  variant="primary"
                  onClick={async () => {
                    if (!job?.id || isApplying) return;
                    setIsApplying(true);
                    setApplyStatus(null);
                    try {
                      await regenerateMutation.mutateAsync({
                        jobId: job.id,
                        voice: jobMeta.voice,
                        scenes: localScenes
                      });
                      setApplyStatus('Beats applied and video re-rendered');
                      setTimeout(() => setApplyStatus(null), 3000);
                    } catch (e: any) {
                      setApplyStatus(`Error: ${e.message}`);
                    } finally {
                      setIsApplying(false);
                    }
                  }}
                  disabled={isApplying || regenerateMutation.isPending}
                >
                  {isApplying ? <Loader2 size={14} className="animate-spin" /> : <Check size={14} />}
                  <span>{isApplying ? 'Re-rendering video...' : 'Apply & re-render'}</span>
                </Button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </dialog>
  );
}
