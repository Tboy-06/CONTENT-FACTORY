# Handoff: where the project stands (15 Dec 2026)

Branch `fix/review-bugs`, pushed. Not merged into `main` (that is the owner's call).
The detailed record of every change is [overnight-log.md](overnight-log.md) (items 1-21).

## What works now
- **Making a video:** topic or pasted script, 20-second sample, Review, full render. Pasted
  scripts get shots from what each line says (quote, figure, steps, list, key word), photo
  searches about the story, and real photos first (Wikimedia, Pexels), generated pictures last.
- **Editing on Review:** re-roll a shot, change its photo search, upload a picture, rewrite a
  line or change the voice. A new voiceover keeps every shot and re-times it to the narration.
- **Assistants:** `backend/mcp_server.py` lets Antigravity, Claude Code or the Claude app drive
  the studio (setup in [mcp-server.md](mcp-server.md)). Tested on a real sample. Not yet added
  to Antigravity's settings: that needs the owner's OK.
- **Brain:** the fine-tuned 4B model (`C:\models\Spark-X2.5-4B-Q4_K_M.gguf`) replaced the old
  one; on real test items it scores 0.991 against 0.970.
- **Harvester:** runs from the startup script, logs to `C:\cf_training\harvester.log`, backs off
  when YouTube refuses subtitles (15, 30, 60, 120 min).
- **Look:** glass panels over soft teal and indigo glows, one teal accent, Segoe UI headings, one main
  button per page, sliding selections, the title folds the sidebar (Ctrl+B). Spec: [superpowers/specs/2026-12-15-studio-edit-suite-design.md](superpowers/specs/2026-12-15-studio-edit-suite-design.md).
- **UI ideas from anime.js, bklit, React Bits and shadcn/ui:** a collection chart on Training,
  rolling numbers, Vault pages, a Review loading skeleton, toasts for every action's outcome,
  and a Ctrl+K palette (`/` searches the page). Survey and next candidates:
  [ui-sources.md](ui-sources.md).

## Checks
- `.venv\Scripts\python.exe -m pytest -q tests` (265 pass), `npx tsc --noEmit -p .` and
  `npm run build` in `frontend/`. After any UI change also check the browser console and look
  at the changed pages in light and dark.

## Open / next
- **Review filmstrip:** the approved design's next part: a strip of the video's shots in order
  (frame, length, line) replacing the grid of beat cards.
- **Training:** upload the rebuilt `C:\cf_training\train.jsonl` (1,967 rows) to Kaggle before the
  next run; run the copilot teacher stage (`STAGES = {"copilot"}`) first.
- **Pexels matching:** most comparable tools match clips to sentences by meaning (image and text
  embeddings), not only keywords; the biggest quality step left for picture choice.
- Test videos 11 (damaged by the old voiceover bug) and 12 (good) are in `output/`; delete them
  when no longer needed (disk space is tight).
- `mcp` must stay below 2.0 until FastAPI moves past 0.115 (2.x needs starlette 1.x).
