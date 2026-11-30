---
category: typography_overflow
occurrences: 4
created_at: 2026-11-14T20:31:28.557788Z
last_updated: 2026-11-26T22:10:48.028787Z
context_topic: stickman
---
# Mistake Rule: Headline text on 9:16 cards must not exceed 28 characters to avoid layout edge clipping.

## Category & Frequency
- **Category:** `#typography_overflow`
- **Occurrences Caught:** 4
- **Last Encountered Topic:** [[topics/stickman|stickman]]

## Bad Pattern (Mistake Caught)
```json
{
  "beat_id": "beat_04",
  "headline": "DEPOSITED RECORD // UNVERIFIED DATE",
  "length": 35
}
```

## Corrected State (Optimal Heuristic)
```json
{
  "beat_id": "beat_04",
  "healed_headline": "DEPOSITED RECORD //",
  "length": 19
}
```

## Permanent Director Directive
> **Rule:** Headline text on 9:16 cards must not exceed 28 characters to avoid layout edge clipping.
