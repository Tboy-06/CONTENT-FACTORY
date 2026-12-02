---
category: typography_overflow
occurrences: 6
created_at: 2026-11-14T20:31:28.557788Z
last_updated: 2026-12-01T05:55:24.463976Z
context_topic: racing
---
# Mistake Rule: Headline text on 9:16 cards must not exceed 28 characters to avoid layout edge clipping.

## Category & Frequency
- **Category:** `#typography_overflow`
- **Occurrences Caught:** 6
- **Last Encountered Topic:** [[topics/racing|racing]]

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
