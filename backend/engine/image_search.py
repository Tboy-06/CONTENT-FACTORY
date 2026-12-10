"""
Search queries for real images, kept separate from the prompts used to generate images.

A generation prompt reads like "Cinematic 35mm photograph of the claw, chiaroscuro lighting,
8k". That is a poor query for Wikimedia Commons or Pexels, and the planner's example prompt
had no subject at all, so archive searches often found nothing and the app fell back to
generated pictures. Each visual beat now carries:

- `search_query`: a few concrete words (names, places, years, objects) for photo and
  footage search. The planner can write it; otherwise it is derived from the narration, the
  visual prompt's subject, or the topic.
- `search_variant`: which search result to use, so shots that share a subject, and re-rolls,
  get different pictures instead of the same top result.
"""

import re
from typing import Any, Dict, List

# Beat types drawn by code (text cards, dossiers, maps); they need no photo.
TEXT_ONLY_TYPES = {"motion_card", "declassified_scan", "evidence_board", "map_flyover", "explainer_2d"}

_STYLE_WORDS = {
    "cinematic", "cinema", "35mm", "50mm", "85mm", "anamorphic", "film", "shot", "shots", "volumetric",
    "chiaroscuro", "shadows", "shadow", "kodak", "grain", "photorealistic", "documentary", "archival",
    "archive", "still", "slow", "dramatic", "push-in", "push", "zoom", "8k", "4k", "uhd", "hd", "lighting",
    "light", "lit", "optical", "texture", "photojournalism", "high", "contrast", "dark", "moody", "plate",
    "scene", "beat", "photograph", "photo", "image", "picture", "vertical", "horizontal", "lens", "macro",
    "close-up", "closeup", "wide", "angle", "bokeh", "rim", "backlight", "key", "tungsten", "atmosphere",
    "tension", "style", "aesthetic", "detailed", "representing", "focused", "frame", "rotation", "orbital",
    "camera", "pan", "dolly", "tracking", "aerial", "drone", "footage", "clip", "render", "rendered",
    "realistic", "ultra", "hyper", "quality", "masterpiece", "epic", "stunning", "beautiful", "vibrant",
    "fog", "haze", "glow", "neon", "silhouette", "twilight", "golden", "hour", "natural", "warm", "cool",
    "teal", "amber", "grade", "graded", "cinematography", "visual", "visuals", "context", "highlights",
}
_STOP_WORDS = {
    "the", "a", "an", "of", "in", "on", "at", "to", "for", "with", "by", "from", "into", "onto", "over",
    "under", "and", "or", "but", "is", "are", "was", "were", "be", "been", "being", "it", "its", "this",
    "that", "these", "those", "as", "while", "who", "whom", "which", "what", "why", "how", "when", "where",
    "behind", "around", "about", "across", "through", "than", "then", "there", "here", "their", "they",
    "them", "his", "her", "him", "she", "he", "we", "our", "you", "your", "my", "me", "every", "each",
    "all", "some", "any", "most", "more", "very", "just", "even", "also", "only", "has", "have", "had",
    "do", "does", "did", "will", "would", "can", "could", "should", "may", "might", "must", "not", "no",
    "show", "shows", "showing", "reveals", "reveal", "everyone", "else", "nobody", "everything",
}
_UNITS = {"km", "kg", "mph", "kph", "usd", "eur", "gbp", "gb", "mb", "tb", "cm", "mm", "ft", "lbs"}
_YEAR = re.compile(r"^(1[5-9]\d\d|20\d\d)s?$")


def _tokens(text: str) -> List[str]:
    return [re.sub(r"^[^\w]+|[^\w'-]+$", "", t) for t in str(text or "").split()]


def clean_search_query(text: str, max_words: int = 6) -> str:
    """A few concrete words from any text: no camera jargon, filler or duplicates."""
    out: List[str] = []
    seen = set()
    for tok in _tokens(text):
        low = tok.lower()
        if not tok or low in _STYLE_WORDS or low in _STOP_WORDS:
            continue
        if len(tok) <= 2 and not tok.isdigit() and not tok.isupper():
            continue
        if low in seen:
            continue
        seen.add(low)
        out.append(tok)
        if len(out) >= max_words:
            break
    return " ".join(out)


def _specific_terms(sentence: str, max_terms: int = 4) -> List[str]:
    """Names and years from narration. The sentence's first word doesn't count as a name."""
    terms: List[str] = []
    raw = str(sentence or "").split()
    for i, tok in enumerate(_tokens(sentence)):
        if not tok:
            continue
        low = tok.lower()
        # A capital right after . ! ? : starts a new sentence; it isn't a name.
        starts_sentence = i == 0 or raw[i - 1].rstrip("\"')”").endswith((".", "!", "?", ":"))
        is_name = tok[0].isupper() and not starts_sentence and low not in _STOP_WORDS and low not in _STYLE_WORDS
        if not _YEAR.match(tok) and (low in _UNITS or any(c in raw[i] for c in "$€£%")):
            continue  # money, percentages and units find no pictures
        if (_YEAR.match(tok) or is_name or (tok.isupper() and len(tok) >= 2 and i > 0)) and low not in {t.lower() for t in terms}:
            terms.append(tok)
        if len(terms) >= max_terms:
            break
    return terms


def derive_search_query(beat: Dict[str, Any], sentence_text: str = "", topic: str = "") -> str:
    """The planner's query if it wrote one, else names/years from the narration, else the
    visual prompt's subject, else the topic."""
    explicit = beat.get("search_query") or beat.get("broll_query")
    if explicit:
        q = clean_search_query(explicit)
        if q:
            return q
    terms = _specific_terms(sentence_text)
    if terms:
        return " ".join(terms)
    subject = clean_search_query(beat.get("visual_prompt") or beat.get("prompt") or "", max_words=5)
    if subject:
        parts = subject.split()
        first = parts[0]
        # "Aggressive seagull" -> "aggressive seagull", but "Great Molasses Flood" is a name.
        next_is_name = len(parts) > 1 and parts[1][:1].isupper()
        if not first.isupper() and not next_is_name:
            subject = first[0].lower() + first[1:] + subject[len(first):]
        return subject
    return clean_search_query(topic) or str(topic or "").strip()


def is_specific_subject(query: str) -> bool:
    """Named or dated subjects (people, places, events) are best found in archives; generic
    ones ("ocean at night") in stock footage."""
    for tok in _tokens(query):
        if tok and (tok[0].isupper() or any(ch.isdigit() for ch in tok)):
            return True
    return False


def generation_prompt(beat: Dict[str, Any]) -> str:
    """The prompt for image generation, with the search subject added when the visual prompt
    is only style words."""
    prompt = str(beat.get("visual_prompt") or beat.get("prompt") or "").strip()
    query = str(beat.get("search_query") or "").strip()
    if query and len(clean_search_query(prompt).split()) < 2:
        return f"{query}, {prompt}" if prompt else query
    return prompt or query


def pick_index(variant: Any, count: int) -> int:
    """Which result to use: cycles when the variant exceeds the number of results."""
    try:
        v = max(0, int(variant or 0))
    except (TypeError, ValueError):
        v = 0
    return v % count if count > 0 else 0


def stamp_search_queries(manifest: Dict[str, Any]) -> Dict[str, Any]:
    """Give every visual beat a search_query and search_variant (existing values are kept)."""
    topic = str(manifest.get("topic") or "")
    used: Dict[str, int] = {}
    sentences = manifest.get("sentences") or []
    pairs = [(s.get("text", ""), b) for s in sentences for b in (s.get("beats") or [])]
    if not pairs:
        pairs = [("", b) for b in (manifest.get("beats") or [])]
    for text, beat in pairs:
        if not isinstance(beat, dict) or beat.get("type") in TEXT_ONLY_TYPES:
            continue
        query = derive_search_query(beat, text, topic)
        if not query:
            continue
        beat["search_query"] = query
        key = query.lower()
        if "search_variant" not in beat:
            beat["search_variant"] = used.get(key, 0)
        used[key] = max(used.get(key, 0), int(beat["search_variant"]) + 1)
    return manifest
