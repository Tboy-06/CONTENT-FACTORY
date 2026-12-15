# Studio look: an edit suite (design, 15 Dec 2026)

## Intent
The studio looked like any dark dashboard (near-black, stock blue accent, Windows' default
font). It should feel like a colourist's edit suite, where the room is neutral grey so the
picture is judged truly and the picture is the brightest thing in it. Approved by the user
("Whole studio look"), starting with the look of every page; the Review filmstrip comes later.

## Goals
- One neutral graphite ramp with no blue tint; the only colour comes from the videos, one teal
  accent for the main action, and the meaning colours (ok, warning, error, record tally).
- Bahnschrift (the DIN-style face Windows ships) for headings, big figures and timecodes;
  Segoe UI stays for body text. Nothing to download.
- One primary (accent) button per page; secondary actions quiet.
- Review: the sign-off bar no longer covers the video preview.
- Light mode follows the same rules (neutral paper, same teal).

## Non-goals
- No change of UI stack (stays React + Tailwind; Astryx would mean rebuilding every page).
- No layout rework of pages beyond the Review overlap; no new features.

## Anti-goals
- A tinted "brand" background, gradients, glows, or a second accent.
- Accent buttons that fail contrast (white on a light teal).

## Tokens
| Role | Dark | Light |
|------|------|-------|
| Sidebar / deepest (`--bg`) | #161617 | #ececea |
| Workspace (`--page`) | #1a1a1b | #f4f4f2 |
| Panel (`--gl`) | #212122 | #ffffff |
| Raised row (`--gl2`) | #29292a | #f7f7f6 |
| Text / muted / faint | #e8e8e6 / #a3a3a0 / #969693 | #1a1a1a / #5a5a57 / #6b6b68 |
| Accent fill, white label (`--ac`) | #0f7f80 (4.8:1) | #0d7173 |
| Accent as text (`--ac-text`) | #4cc3c3 | #0b6b6e |

Type: `--font-display: Bahnschrift` at `font-stretch: 87.5%` (semi-condensed) with tabular
digits for timecodes and figures; headings 500 weight; body Segoe UI Variable.

## Approaches considered
1. **Token-level restyle (chosen):** nearly every colour already comes from
   `frontend/src/styles/tokens.css`, so changing the tokens and heading/figure/timecode classes
   restyles every page at once with little risk.
2. Page-by-page restyle: more control, much more work and drift between pages.
3. Switch to Astryx: a rebuild of every page; rejected (non-goal).

## Left to the builder
Exact hover shades, focus ring, the brand mark, and which secondary buttons become quiet on
each page.
