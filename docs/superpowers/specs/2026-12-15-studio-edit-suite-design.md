# Studio look: an edit suite (design, 15 Dec 2026)

## Intent
The studio looked like any dark dashboard (near-black, stock blue accent, Windows' default
font). It should feel like a colourist's edit suite, where the room is neutral grey so the
picture is judged truly and the picture is the brightest thing in it. Approved by the user
("Whole studio look"), starting with the look of every page; the Review filmstrip comes later.

## Goals
- One neutral graphite ramp with no blue tint; the only colour comes from the videos, one teal
  accent for the main action, and the meaning colours (ok, warning, error, record tally).
- Segoe UI Variable Display for headings and big figures, Cascadia Mono for timecodes, both with
  equal-width digits. (Bahnschrift, a narrow DIN-style face, was tried first; the owner found it
  odd to read, so it was dropped on 15 Dec.)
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

Type: `--font-display: Segoe UI Variable Display` at normal width, weight 600, tabular digits for
figures; timecodes in Cascadia Mono; body Segoe UI Variable Text.

## Approaches considered
1. **Token-level restyle (chosen):** nearly every colour already comes from
   `frontend/src/styles/tokens.css`, so changing the tokens and heading/figure/timecode classes
   restyles every page at once with little risk.
2. Page-by-page restyle: more control, much more work and drift between pages.
3. Switch to Astryx: a rebuild of every page; rejected (non-goal).

## Left to the builder
Exact hover shades, focus ring, the brand mark, and which secondary buttons become quiet on
each page.

## Update, 15 Dec: glass, at the owner's request
The owner found the flat grey too plain and asked for a glassy look, livelier buttons,
sliding tabs and a sidebar that folds from its title. Changed in `frontend/src/styles/tokens.css`:
- **Backdrop:** dark base with a teal glow (top left) and an indigo glow (bottom right) and
  a fine grain; light mode uses pale teal and periwinkle.
- **Glass:** panels are frosted (`backdrop-filter: blur(18px) saturate(150%)`) with a hairline
  edge, a top highlight, a diagonal sheen and a pointer spotlight (React Bits' Spotlight
  Card); sidebar, header, menus, toasts and the palette use a denser glass. A solid fallback
  applies where blur is unsupported. Tests check text stays at 4.5:1 or better on glass over
  each backdrop colour.
- **Buttons:** hover sweeps a sheen across (React Bits' Glare Hover), lifts a pixel and adds
  a shadow; the primary button glows teal; press scales down.
- **Sliding selection:** every choice group, the sidebar and the tab strips glide their
  highlight to the new selection with CSS anchor positioning (`anchor-scope` per group);
  static where unsupported, instant under reduced motion.
- **Sidebar:** the "Content Factory" title folds and unfolds it (also Ctrl+B) and it is
  remembered between visits; the bottom Collapse button is gone.
