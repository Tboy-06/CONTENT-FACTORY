# Ideas taken from four UI libraries (15 Dec 2026)

Every section of each site was surveyed: anime.js (engine docs), bklit (23 charts, 18 chart
utilities, 60 recipes, effects, blocks), React Bits (221 components in text animations,
animations, components and backgrounds) and shadcn/ui (all components and AI Elements).
Nothing was installed: each idea is rebuilt small, on the studio's own tokens, so the
edit-suite look ([design](superpowers/specs/2026-12-15-studio-edit-suite-design.md)) holds.

## Built

| Idea | From | Where | File |
|------|------|-------|------|
| Line chart with grid, time axis, hover crosshair and readout; one line on a tight scale | bklit Line Chart, Tooltip, "Monochrome" recipe | Training: examples collected over time (a stall is a flat line) | `components/CollectionChart.tsx`, `backend/engine/harvest_history.py` |
| Line draws itself in once | anime.js `createDrawable` (done with SVG `pathLength` + CSS) | the chart above | `styles/tokens.css` `.chart-draw` |
| Numbers roll to their new value | React Bits Count Up; bklit blocks' animated KPI numbers | Training total and usable count | `components/CountUp.tsx` |
| Pages for long lists, accessible | shadcn Pagination | Vault video library (8 per page, hidden on one page) | `components/Pagination.tsx` |
| Loading in the page's own shape | shadcn Skeleton + shimmer utility | Review while the storyboard loads | `pages/QC1.tsx`, `.skeleton` |
| Outcome messages | shadcn Toast / Sonner | every action with `meta` in `api/client.ts`; Review's failures used to go only to the console | `components/Toaster.tsx` |
| Ctrl+K palette for pages, videos and actions | shadcn Command | everywhere (`/` now searches the page) | `components/CommandPalette.tsx` |

All of these respect reduced motion, and the chart, palette and pagination carry the
screen-reader roles their originals use (img summary, combobox and listbox, nav with
`aria-current`).

## Next candidates (fit the studio, not built yet)

| Idea | From | Where it would go |
|------|------|-------------------|
| Draggable split between preview and storyboard | shadcn Resizable | Review |
| Edits shown as cards to approve, example requests | shadcn AI Elements: Tool, Confirmation, Suggestion | Director chat drawer |
| Jobs slide between columns when their step changes | anime.js Layout (or the View Transitions API the studio already uses) | Pipeline stage board |
| Render queue on a time axis | bklit Gantt | Pipeline |
| Reference band for the harvester's paused periods | bklit Band / Reference area | Training chart |
| Hover card with a video's details | shadcn Hover Card | Overview and Pipeline rows |

## Left out, and why
- **React Bits backgrounds (69), cursor effects, glitch, glow, 3D and tilt cards, magic
  bento, dock:** decoration. The design keeps the interface neutral so the videos are the
  only colour.
- **bklit glows, skies, WebGL shader reveals, particle lines, dither:** same reason; also GPU
  cost on a laptop that renders video.
- **anime.js morphing, motion paths, text scramble and split, draggable physics:** nothing
  in the studio needs them; motion only answers an action.
- **Charts with no data here** (candlestick, choropleth, sankey, sunburst, funnel, radar,
  box plot, waterfall, profit/loss) and **inputs with no use here** (OTP, calendar, date
  picker, questionnaire).
- **Installing the libraries:** bklit and shadcn expect a shadcn project setup; the studio
  is plain React + Tailwind with its own tokens, so each idea is rebuilt in a few dozen lines.
