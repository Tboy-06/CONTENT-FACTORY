import {
  Cpu,
  ShieldAlert,
  Clapperboard,
  Zap,
  Layers,
  Palette,
  Flame,
  Monitor,
  Smile
} from 'lucide-react';

export interface UnifiedStyleDef {
  id: string;
  code: string;
  label: string;
  shortLabel: string;
  category: 'Auto' | 'Documentary & Cinema' | 'Explainer & 2D' | 'Stylized & Tech';
  cpm: string;
  legacyGenre: string;
  defaultPreset: string;
  anamorphic?: boolean;
  variant: 'info' | 'success' | 'warning' | 'danger' | 'neutral';
  desc: string;
  styleAnchor: string;
  Icon: any;
}

export const UNIFIED_STYLES: UnifiedStyleDef[] = [
  {
    id: 'auto',
    code: 'AUTO',
    label: 'Auto match',
    shortLabel: 'Auto match',
    category: 'Auto',
    cpm: 'Dynamic',
    legacyGenre: 'auto',
    defaultPreset: 'Dark Documentary',
    variant: 'neutral',
    desc: 'Matches U1 to U8 visual style, cut pace, and sound mix to your topic',
    styleAnchor:
      'Cinematic 35mm documentary and editorial visual language adapted dynamically to subject matter, natural volumetric lighting, high-contrast focal separation',
    Icon: Cpu
  },
  {
    id: 'u1_documentary',
    code: 'U1',
    label: 'U1: Archival documentary',
    shortLabel: 'U1 Archival doc',
    category: 'Documentary & Cinema',
    cpm: '18-24 cpm',
    legacyGenre: 'crime_doc',
    defaultPreset: 'Dark Documentary',
    variant: 'neutral',
    desc: 'Declassified dossiers, evidence boards, and archival radio EQ',
    styleAnchor:
      'Archival 35mm investigative documentary photography, Fincher chiaroscuro shadows, cold cobalt-amber contrast, tactile vellum dossiers, natural 35mm grain',
    Icon: ShieldAlert
  },
  {
    id: 'u2_cinema',
    code: 'U2',
    label: 'U2: Cinema and neo-noir',
    shortLabel: 'U2 Cinema',
    category: 'Documentary & Cinema',
    cpm: '12-18 cpm',
    legacyGenre: 'movie_cinema',
    defaultPreset: 'Vintage 35mm',
    anamorphic: true,
    variant: 'neutral',
    desc: '2.35:1 letterbox framing, 35mm halation, and slow depth moves',
    styleAnchor:
      '2.35:1 anamorphic 35mm Kodak cinema frame, moody neo-noir chiaroscuro shadows, subtle highlight halation, shallow depth-of-field bokeh',
    Icon: Clapperboard
  },
  {
    id: 'u3_motion_ui',
    code: 'U3',
    label: 'U3: Motion UI and tech',
    shortLabel: 'U3 Motion UI',
    category: 'Explainer & 2D',
    cpm: '28-38 cpm',
    legacyGenre: 'viral_edu',
    defaultPreset: 'Minimalist Studio',
    variant: 'neutral',
    desc: 'Stat counters, workflow steppers, and UI click Foley',
    styleAnchor:
      'Clean high-contrast modern motion-graphics interface and studio product macro lighting, crisp geometric hierarchy, soft rim lighting',
    Icon: Zap
  },
  {
    id: 'u4_explainer_2d',
    code: 'U4',
    label: 'U4: 2D and stickman',
    shortLabel: 'U4 2D sketch',
    category: 'Explainer & 2D',
    cpm: '24-34 cpm',
    legacyGenre: 'viral_edu',
    defaultPreset: 'Minimalist Studio',
    variant: 'neutral',
    desc: 'CPU-rendered 2D stickman and sketchpad diagrams (0 MB VRAM)',
    styleAnchor:
      'Clean 2D hand-drawn expressive vector and stickman visual metaphor on warm tactile studio canvas, bold dark ink linework, clear single-idea staging',
    Icon: Layers
  },
  {
    id: 'u5_stylized_anime',
    code: 'U5',
    label: 'U5: Painterly and anime',
    shortLabel: 'U5 Painterly',
    category: 'Stylized & Tech',
    cpm: '20-28 cpm',
    legacyGenre: 'movie_cinema',
    defaultPreset: 'Cyberpunk Neo-Noir',
    variant: 'neutral',
    desc: 'Cel-shaded and painterly plates with directional light shafts',
    styleAnchor:
      'Masterwork stylized cel-shaded anime and painterly background illustration, atmospheric volumetric light shafts, rich color harmony',
    Icon: Palette
  },
  {
    id: 'u6_retro_thriller',
    code: 'U6',
    label: 'U6: Retro CRT and thriller',
    shortLabel: 'U6 Retro CRT',
    category: 'Stylized & Tech',
    cpm: '38-52 cpm',
    legacyGenre: 'action_hype',
    defaultPreset: 'Cyberpunk Neo-Noir',
    variant: 'neutral',
    desc: 'Fast cuts, CRT phosphor texture, title cards, and camera shake',
    styleAnchor:
      'High-tension analog CRT phosphor thriller and bleach-bypass cinema aesthetic, crushed blacks, neon cyan-crimson rim contrast, kinetic handheld energy',
    Icon: Flame
  },
  {
    id: 'u7_pixel_world',
    code: 'U7',
    label: 'U7: Isometric and pixel',
    shortLabel: 'U7 Pixel world',
    category: 'Stylized & Tech',
    cpm: '22-30 cpm',
    legacyGenre: 'viral_edu',
    defaultPreset: 'Cyberpunk Neo-Noir',
    variant: 'neutral',
    desc: '16-bit pixel art and isometric dioramas with tilt-shift depth',
    styleAnchor:
      'Crisp HD-2D 16-bit pixel art and isometric miniature diorama world, warm volumetric lighting across sharp pixel architecture, clean silhouettes',
    Icon: Monitor
  },
  {
    id: 'u8_studio_presenter',
    code: 'U8',
    label: 'U8: Studio presenter',
    shortLabel: 'U8 Presenter',
    category: 'Explainer & 2D',
    cpm: '25-35 cpm',
    legacyGenre: 'comedy_skit',
    defaultPreset: 'Vintage 35mm',
    variant: 'neutral',
    desc: 'Direct studio framing, 1.35x punch-ins, and 0.3s beat pauses',
    styleAnchor:
      'Direct-to-camera studio presenter and expressive character framing, 50mm f/1.8 key light with warm tungsten practicals, crisp conversational energy',
    Icon: Smile
  }
];

const LEGACY_MAP: Record<string, string> = {
  crime_doc: 'u1_documentary',
  movie_cinema: 'u2_cinema',
  viral_edu: 'u3_motion_ui',
  action_hype: 'u6_retro_thriller',
  comedy_skit: 'u8_studio_presenter'
};

export function normalizeStyleId(raw?: string | null): string {
  const clean = String(raw || 'auto').trim().toLowerCase();
  if (clean in LEGACY_MAP) return LEGACY_MAP[clean];
  const found = UNIFIED_STYLES.find(
    (s) => s.id === clean || s.code.toLowerCase() === clean
  );
  return found ? found.id : 'auto';
}

export function resolveStyleMeta(raw?: string | null): UnifiedStyleDef {
  const id = normalizeStyleId(raw);
  return UNIFIED_STYLES.find((s) => s.id === id) || UNIFIED_STYLES[0];
}

export function matchesStyleFilter(jobGenreOrStyle: string | undefined, filterId: string): boolean {
  if (filterId === 'all') return true;
  const normJob = normalizeStyleId(jobGenreOrStyle || 'u1_documentary');
  const normFilter = normalizeStyleId(filterId);
  return normJob === normFilter || jobGenreOrStyle === filterId;
}

export function formatClientFiveBlockPrompt(params: {
  topic: string;
  styleId: string;
  stylePreset: string;
  aspectRatio: string;
  anchorName?: string;
}): string {
  const meta = resolveStyleMeta(params.styleId);
  const framing =
    params.aspectRatio === '9:16'
      ? '9:16 vertical portrait safe-zone framing (focal subject in upper-middle 65%)'
      : '16:9 widescreen cinema framing with foreground-background depth';
  const subj = params.topic.trim() || 'Declassified historical investigation';
  const refNote = params.anchorName ? ` (Anchored to reference frame: ${params.anchorName})` : '';
  return [
    `[STYLE ANCHOR]: ${meta.styleAnchor}; ${params.stylePreset} LUT; ${framing}.`,
    `[FIRST FRAME]: Crisp opening keyframe establishing ${subj}, grounded lighting and silhouette clarity${refNote}.`,
    `[TIMED ACTION]: [0.0s-2.0s] Primary subject establishes physical motion in scene; [2.0s-4.0s] Camera executes natural push-in revealing the key detail.`,
    `[SFX & AMBIENCE]: 3-layer causal Foley synced to movement over continuous room tone.`,
    `[STRICTLY FORBIDDEN]: No garbled text overlays, no subtitles, no watermarks, no UI chrome, no deformed hands or morphing anatomy.`
  ].join('\n');
}
