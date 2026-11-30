---
category: typography_overflow
occurrences: 2
created_at: 2026-11-14T20:37:31.312812Z
last_updated: 2026-11-26T22:10:48.065370Z
context_topic: stickman
---
# Mistake Rule: Card highlight badges must not exceed 35 characters to fit high-contrast pill geometry.

## Category & Frequency
- **Category:** `#typography_overflow`
- **Occurrences Caught:** 2
- **Last Encountered Topic:** [[topics/stickman|stickman]]

## Bad Pattern (Mistake Caught)
```json
{
  "beat_id": "beat_05",
  "highlight": "STICK FIGU * ARCHIVE * UNVERIFIED DATE",
  "length": 38
}
```

## Corrected State (Optimal Heuristic)
```json
{
  "beat_id": "beat_05",
  "healed_highlight": "STICK FIGU * ARCHIVE *",
  "length": 22
}
```

## Permanent Director Directive
> **Rule:** Card highlight badges must not exceed 35 characters to fit high-contrast pill geometry.
