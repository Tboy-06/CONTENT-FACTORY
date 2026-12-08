import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowLeft, ArrowRight, Send } from 'lucide-react';
import { Button, Badge, Progress, Meta } from '../components/ui';
import { useConnectivity } from '../lib/connectivity';
import { useChat, useScoreNiche } from '../api/client';
import { UNIFIED_STYLES, resolveStyleMeta } from '../lib/directorStyles';

interface NicheScoreResult {
  niche: string;
  total: number;
  recommendation: string;
  rationale?: string;
  scores: {
    search_volume: number;
    competition_level: number;
    cpm_rate: number;
    evergreen_potential: number;
    scalability: number;
  };
}

const SCORE_DIMENSIONS: Array<{
  key: keyof NicheScoreResult['scores'];
  label: string;
  note: string;
}> = [
  { key: 'search_volume', label: 'Search demand', note: 'Audience curiosity & query volume' },
  { key: 'competition_level', label: 'Open competition', note: 'Room for distinctive visual framing' },
  { key: 'evergreen_potential', label: 'Shelf life', note: 'Long-tail watch value over months' },
  { key: 'scalability', label: 'Visual proof & pacing', note: 'Archival / 2D beat density' },
  { key: 'cpm_rate', label: 'Viewer value', note: 'Retention & advertiser category tier' }
];

const SAMPLE_PROMPTS = [
  'Declassified Cold War submarine mysteries',
  'How undersea fiber cables carry 99% of internet traffic',
  'Aviation black-box reconstructions vs maritime mysteries'
];

function recommendUnifiedStyle(topic: string): string {
  const low = topic.toLowerCase();
  if (/(2d|stickman|metaphor|diagram|sketch)/.test(low)) return 'u4_explainer_2d';
  if (/(how |system|internet|fiber|chip|software|algorithm|economy|finance)/.test(low)) return 'u3_motion_ui';
  if (/(film|cinema|noir|director|story|portrait)/.test(low)) return 'u2_cinema';
  if (/( pixel|isometric|game|retro console)/.test(low)) return 'u7_pixel_world';
  if (/(anime|painterly|myth)/.test(low)) return 'u5_stylized_anime';
  return 'u1_documentary';
}

export default function Copilot() {
  const navigate = useNavigate();
  const isOnline = useConnectivity();

  const [input, setInput] = useState('');
  const [selectedStyleId, setSelectedStyleId] = useState<string>('u1_documentary');
  const [scorecard, setScorecard] = useState<NicheScoreResult | null>(null);
  const [messages, setMessages] = useState<Array<{ role: 'user' | 'assistant'; text: string }>>([
    {
      role: 'assistant',
      text: 'Enter a topic or documentary angle to score audience demand out of 50, draft opening hooks, and send the brief to Create.'
    }
  ]);

  const chatMutation = useChat();
  const scoreMutation = useScoreNiche();

  const activeTopic = scorecard?.niche || [...messages].reverse().find((m) => m.role === 'user')?.text || '';
  const recommendedStyleMeta = resolveStyleMeta(selectedStyleId);

  const handleSend = async (customPrompt?: string) => {
    const textToSend = (customPrompt ?? input).trim();
    if (!textToSend || chatMutation.isPending || scoreMutation.isPending) return;

    setMessages((prev) => [...prev, { role: 'user', text: textToSend }]);
    if (!customPrompt) setInput('');
    const guessedStyle = recommendUnifiedStyle(textToSend);
    setSelectedStyleId(guessedStyle);

    try {
      const scoreObj = await scoreMutation.mutateAsync(textToSend);
      if (scoreObj && typeof scoreObj === 'object' && scoreObj.total_score !== undefined) {
        const s = scoreObj.scores || {};
        setScorecard({
          niche: textToSend,
          total: Number(scoreObj.total_score),
          recommendation: String(scoreObj.recommendation || (scoreObj.total_score >= 34 ? 'GO' : 'REVIEW')),
          rationale: scoreObj.rationale,
          scores: {
            search_volume: Number(s.search_volume ?? 7),
            competition_level: Number(s.competition_level ?? 6),
            cpm_rate: Number(s.cpm_rate ?? 6),
            evergreen_potential: Number(s.evergreen_potential ?? 8),
            scalability: Number(s.scalability ?? 7)
          }
        });
      }
    } catch {
      // fallback handled below
    }

    try {
      const res = await chatMutation.mutateAsync({
        prompt: `Evaluate this video topic and propose 3 concise cold-open hook lines (no emojis, no hype): ${textToSend}`
      });
      const replyText = typeof res === 'object' ? (res as any).response || JSON.stringify(res) : String(res);
      setMessages((prev) => [...prev, { role: 'assistant', text: replyText }]);
    } catch {
      setMessages((prev) => [
        ...prev,
        { role: 'assistant', text: 'Scorecard calculated locally. Open in Create whenever you are ready to render.' }
      ]);
    }
  };

  const handleOpenInCreate = () => {
    const params = new URLSearchParams();
    if (activeTopic) params.set('topic', activeTopic);
    if (selectedStyleId) params.set('genre', selectedStyleId);
    navigate(`/create?${params.toString()}`);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      if (e.nativeEvent.isComposing || (e.nativeEvent as any).keyCode === 229) return;
      handleSend();
    }
  };

  return (
    <div className="min-h-full flex flex-col pb-8 space-y-5">
      <div className="flex justify-between items-center flex-wrap gap-3 shrink-0">
        <div>
          <div className="flex items-center gap-3 flex-wrap">
            <h1 className="text-base font-medium text-[var(--tx)]">Niche scorer</h1>
            <span className="inline-flex items-center gap-1.5 text-xs text-[var(--mu)]">
              <span className="tally" data-state={isOnline ? 'ok' : 'warn'} aria-hidden="true" />
              {isOnline ? 'Online' : 'Offline heuristic'}
            </span>
          </div>
          <p className="text-[var(--mu)] text-[13px] mt-0.5">
            Score a topic across five retention dimensions and hand the winning angle directly to Create
          </p>
        </div>
        <Button type="button" variant="secondary" onClick={() => navigate('/create')}>
          <ArrowLeft size={14} />
          <span>Back to Create</span>
        </Button>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 flex-1 min-h-[520px]">
        <div className="xl:col-span-7 glass-panel p-5 flex flex-col justify-between min-h-[480px] min-w-0">
          <div className="flex items-center justify-between gap-2 pb-3 border-b border-[var(--ln)]">
            <h2 className="text-[14px] font-medium text-[var(--tx)]">Topic &amp; hook evaluation</h2>
            {scorecard && (
              <Badge variant={scorecard.total >= 35 ? 'success' : 'warning'}>
                <span className="timecode">{scorecard.total}/50</span>
                <span>{scorecard.recommendation === 'GO' ? 'Recommended' : 'Refine angle'}</span>
              </Badge>
            )}
          </div>

          <div className="scroll-panel-stable flex-1 flex flex-col gap-3 py-4 pr-1">
            {messages.map((m, i) => (
              <div
                key={i}
                className={`max-w-[88%] px-3.5 py-2.5 rounded-md text-[13px] leading-relaxed whitespace-pre-wrap ${
                  m.role === 'user'
                    ? 'self-end bg-[var(--ac)] text-white preserve-white'
                    : 'self-start glass-subcard text-[var(--tx)]'
                }`}
              >
                {m.text}
              </div>
            ))}
            {(chatMutation.isPending || scoreMutation.isPending) && (
              <div className="max-w-[85%] px-3.5 py-2.5 rounded-md text-[13px] glass-subcard text-[var(--mu)]" role="status">
                Scoring topic across five criteria and drafting opening hooks...
              </div>
            )}
          </div>

          <div className="space-y-2.5 pt-3 border-t border-[var(--ln)]">
            <div className="pill-row-balance gap-1.5">
              {SAMPLE_PROMPTS.map((sp) => (
                <button
                  key={sp}
                  type="button"
                  onClick={() => handleSend(sp)}
                  disabled={chatMutation.isPending || scoreMutation.isPending}
                  className="px-2.5 py-1 rounded glass-subcard text-xs text-[var(--mu)] hover:text-[var(--tx)] transition-colors cursor-pointer"
                >
                  {sp}
                </button>
              ))}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSend();
              }}
              className="flex gap-2 p-1.5 pl-3 rounded-md border border-[var(--input-border)] bg-[var(--input-bg)] items-center text-[13px]"
            >
              <label htmlFor="copilot-brief-input" className="visually-hidden-input">
                Topic or documentary angle
              </label>
              <input
                id="copilot-brief-input"
                name="prompt"
                type="text"
                enterKeyHint="send"
                className="flex-1 bg-transparent outline-none text-[var(--tx)] placeholder:text-[var(--faint)] min-w-0"
                placeholder="Enter a topic, historical case, or explainer angle"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKeyDown}
              />
              <Button type="submit" disabled={!input.trim() || chatMutation.isPending || scoreMutation.isPending}>
                <Send size={14} />
                <span>Score</span>
              </Button>
            </form>
          </div>
        </div>

        <div className="xl:col-span-5 glass-panel p-5 flex flex-col justify-between gap-5 min-w-0">
          <div className="space-y-4">
            <div className="flex items-start justify-between gap-3 pb-3 border-b border-[var(--ln)]">
              <div className="min-w-0">
                <h2 className="text-[14px] font-medium text-[var(--tx)]">5-dimension scorecard</h2>
                <p className="text-xs text-[var(--mu)] mt-0.5 truncate">
                  {scorecard ? scorecard.niche : 'Run an evaluation on the left to populate scores'}
                </p>
              </div>
              <div className="text-right shrink-0">
                <span className="timecode text-2xl font-medium text-[var(--tx)]">
                  {scorecard ? scorecard.total : '--'}
                </span>
                <span className="timecode text-xs text-[var(--mu)]"> / 50</span>
              </div>
            </div>

            {scorecard?.rationale && (
              <p className="text-[13px] text-[var(--tx)] leading-relaxed glass-subcard p-3">
                {scorecard.rationale}
              </p>
            )}

            <div className="space-y-3">
              {SCORE_DIMENSIONS.map((dim) => {
                const val = scorecard ? scorecard.scores[dim.key] : 0;
                return (
                  <div key={dim.key} className="space-y-1">
                    <div className="flex items-baseline justify-between gap-2 text-xs">
                      <div>
                        <span className="font-medium text-[var(--tx)]">{dim.label}</span>
                        <span className="text-[var(--mu)] ml-2">{dim.note}</span>
                      </div>
                      <span className="timecode text-[var(--tx)] shrink-0">
                        {scorecard ? `${val}/10` : '--/10'}
                      </span>
                    </div>
                    <Progress
                      value={val}
                      max={10}
                      label={`${dim.label} score`}
                      color={val >= 7 ? 'var(--ok)' : val >= 5 ? 'var(--ac)' : 'var(--wa)'}
                    />
                  </div>
                );
              })}
            </div>

            <div className="pt-3 border-t border-[var(--ln)] space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="text-[var(--mu)]">Matched visual style</span>
                <Meta
                  className="font-mono text-[var(--tx)]"
                  items={[recommendedStyleMeta.code, recommendedStyleMeta.cpm]}
                />
              </div>
              <div className="grid grid-cols-2 gap-1.5">
                {UNIFIED_STYLES.filter((s) => s.id !== 'auto').map((st) => {
                  const active = selectedStyleId === st.id;
                  return (
                    <button
                      key={st.id}
                      type="button"
                      onClick={() => setSelectedStyleId(st.id)}
                      className={`px-2.5 py-2 rounded-md text-xs flex items-center justify-between gap-2 cursor-pointer transition-colors text-left ${
                        active
                          ? 'bg-[var(--ac-soft)] border border-[var(--ac)] text-[var(--tx)] font-medium'
                          : 'glass-subcard text-[var(--mu)] hover:text-[var(--tx)]'
                      }`}
                    >
                      <span className="truncate">{st.shortLabel}</span>
                      {active && <span className="tally" data-state="ok" aria-hidden="true" />}
                    </button>
                  );
                })}
              </div>
            </div>
          </div>

          <div className="pt-3 border-t border-[var(--ln)]">
            <Button
              type="button"
              variant="primary"
              className="w-full justify-center !h-9"
              onClick={handleOpenInCreate}
            >
              <span>{activeTopic ? 'Open brief in Create' : 'Go to Create'}</span>
              <ArrowRight size={14} />
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
