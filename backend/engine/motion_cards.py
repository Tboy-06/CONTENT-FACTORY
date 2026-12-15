"""
CONTENT-FACTORY Engine: Documentary Motion Cards
------------------------------------------------
Generates 1080x1920 kinetic typography & stat cards for rapid documentary beats:
1. red_slam_word: Bold title with striking red accent block
2. stat_counter: Huge metric/numeric display with context
3. 3_item_list: 3-point strategic bullet breakdown
4. quote_box: High-contrast quotation with source attribution
"""

from __future__ import annotations

import logging
import os
from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger("engine.motion_cards")


FONTS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "assets", "fonts"))


def _load_ttf(filename: str, size: int) -> ImageFont.FreeTypeFont:
    candidate = os.path.join(FONTS_DIR, filename)
    if os.path.exists(candidate):
        return ImageFont.truetype(candidate, size)
    return ImageFont.truetype(filename, size)


def get_fonts():
    """Loads bundled open-license studio fonts (Anton, Montserrat Black, Inter Bold) with safe fallback."""
    try:
        font_huge = _load_ttf("Anton-Regular.ttf", 80)
        font_large = _load_ttf("Montserrat-Black.ttf", 54)
        font_medium = _load_ttf("Inter-Bold.ttf", 38)
        font_mono = _load_ttf("Montserrat-Black.ttf", 32)
        font_small = _load_ttf("Inter-Bold.ttf", 28)
    except Exception:
        font_huge = ImageFont.load_default()
        font_large = font_huge
        font_medium = font_huge
        font_mono = font_huge
        font_small = font_huge
    return font_huge, font_large, font_medium, font_mono, font_small


def _text_w(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont) -> int:
    return int(draw.textlength(text, font=font))


def _text_h(font: ImageFont.FreeTypeFont) -> int:
    top, bottom = font.getbbox("Ag")[1], font.getbbox("Ag")[3]
    return int(bottom - top)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int, max_lines: int) -> list:
    """Greedy word wrap to max_w pixels; the last line gets an ellipsis if text remains."""
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if _text_w(draw, trial, font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
            if len(lines) == max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    used = sum(len(line.split()) for line in lines)
    if used < len(words) and lines:
        last = lines[-1]
        while last and _text_w(draw, last + "…", font) > max_w:
            last = last.rsplit(" ", 1)[0] if " " in last else last[:-1]
        lines[-1] = last + "…"
    return lines


def _draw_star(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, fill) -> None:
    """Five-point star polygon (the bundled fonts have no ★ glyph)."""
    import math
    pts = []
    for i in range(10):
        rad = r if i % 2 == 0 else r * 0.45
        ang = -math.pi / 2 + i * math.pi / 5
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    draw.polygon(pts, fill=fill)


def render_motion_card(
    template: str,
    headline: str,
    highlight: str,
    output_path: str,
    width: int = 1080,
    height: int = 1920
) -> str:
    """Renders a documentary-grade 1080x1920 plate based on the chosen template."""
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    font_huge, font_large, font_medium, font_mono, font_small = get_fonts()

    # Dark documentary base (deep obsidian charcoal)
    img = Image.new("RGB", (width, height), color=(14, 16, 22))
    draw = ImageDraw.Draw(img)

    # Subtle cinematic border lines
    margin_x = 48
    header_line_y = int(height * 0.12)
    footer_line_y = height - int(height * 0.10)
    header_text_y = int(height * 0.06)
    center_y = height // 2
    max_box_w = width - 160

    draw.rectangle([margin_x, margin_x, width - margin_x, height - margin_x], outline=(35, 40, 52), width=2)
    draw.line([margin_x, header_line_y, width - margin_x, header_line_y], fill=(28, 33, 44), width=1)
    draw.line([margin_x, footer_line_y, width - margin_x, footer_line_y], fill=(28, 33, 44), width=1)

    # Top Brand / Header
    draw.text((80, header_text_y), "DOCUMENTARY EVIDENCE ARCHIVE", fill=(100, 116, 139), font=font_small)
    draw.text((width - 240, header_text_y), "CLASSIFIED", fill=(239, 68, 68), font=font_small)

    tpl = template.lower().strip()

    if tpl == "red_slam_word":
        # Headline in white above center
        headline_y = center_y - 80
        draw.text((90, headline_y), headline.upper()[:40], fill=(148, 163, 184), font=font_medium)

        # Huge red highlight box centered vertically
        hl_text = highlight.upper()[:32]
        box_y = center_y + 10
        box_h = 120
        box_w = min(max_box_w, _text_w(draw, hl_text, font_huge) + 50)
        draw.rectangle([80, box_y, 80 + box_w, box_y + box_h], fill=(220, 38, 38))
        draw.text((105, box_y + 20), hl_text, fill=(255, 255, 255), font=font_huge)

    elif tpl == "stat_counter":
        # Category label above center
        headline_y = center_y - 90
        stat_y = center_y - 10
        underline_y = center_y + 110
        draw.text((90, headline_y), headline.upper()[:40], fill=(148, 163, 184), font=font_medium)

        # Gigantic stat counter number
        draw.text((90, stat_y), highlight.upper()[:24], fill=(248, 250, 252), font=font_huge)

        # Underline accent
        stat_w = _text_w(draw, highlight.upper()[:24], font_huge)
        draw.rectangle([90, underline_y, 90 + min(max_box_w - 10, max(120, stat_w)), underline_y + 8], fill=(59, 130, 246))

    elif tpl == "3_item_list":
        item_step = 80 if height < 1200 else 110
        start_y = center_y - 40
        headline_y = start_y - 85
        draw.text((90, headline_y), headline.upper()[:40], fill=(248, 250, 252), font=font_large)

        items = [i.strip() for i in highlight.split("·") if i.strip()]
        if not items:
            items = [highlight[:24], "Critical Finding", "Declassified"]

        for idx, item in enumerate(items[:3]):
            y = start_y + (idx * item_step)
            # Item badge
            draw.rectangle([90, y, 150, y + 55], fill=(30, 58, 138))
            draw.text((106, y + 10), f"0{idx+1}", fill=(186, 230, 253), font=font_small)
            # Item text
            draw.text((180, y + 8), item[:42], fill=(226, 232, 240), font=font_medium)

    elif tpl in ("workflow_stepper", "dev_stepper"):
        # Video 1 Matt Pocock multi-step pill stepper
        headline_y = center_y - 120
        draw.text((90, headline_y), headline.upper()[:40], fill=(248, 250, 252), font=font_large)

        # Parse steps from highlight (e.g. "install > setup > grill > spec > tickets > implement > review")
        raw_steps = [s.strip() for s in highlight.replace(">", ",").replace("·", ",").split(",") if s.strip()]
        if not raw_steps:
            raw_steps = ["install", "setup", "grill", "spec", "tickets", "implement", "review"]

        start_y = center_y - 20
        labels = [f"   {n.upper()[:12]}" for n in raw_steps[:6]]
        pill_w = min((width - 180) // 2, max(160, max(_text_w(draw, t, font_small) for t in labels) + 32))
        pill_h = 52
        for idx, step_name in enumerate(raw_steps[:6]):
            col = idx % 2
            row = idx // 2
            px = 90 + col * (pill_w + 24)
            py = start_y + row * (pill_h + 18)

            # Active/completed state vs pending
            is_done = idx < 2
            is_active = idx == 2
            bg_color = (22, 101, 52) if is_done else ((30, 58, 138) if is_active else (30, 41, 59))
            border_color = (74, 222, 128) if is_done else ((96, 165, 250) if is_active else (51, 65, 85))

            draw.rectangle([px, py, px + pill_w, py + pill_h], fill=bg_color, outline=border_color, width=2)
            # Status marks are drawn shapes: the bundled fonts lack check/arrow glyphs.
            mx, my = px + 14, py + pill_h // 2
            if is_done:
                draw.line([(mx, my), (mx + 5, my + 6), (mx + 14, my - 7)], fill=(255, 255, 255), width=3)
            elif is_active:
                draw.polygon([(mx, my - 8), (mx + 12, my), (mx, my + 8)], fill=(255, 255, 255))
            sb = font_small.getbbox("A")
            draw.text((px + 36, py + (pill_h - (sb[3] - sb[1])) // 2 - sb[1]), step_name.upper()[:12], fill=(255, 255, 255), font=font_small)

    elif tpl in ("star_badge", "metric_hook"):
        # Glowing star metric badge (e.g. ★ 320,000 STARS)
        headline_y = center_y - 100
        draw.text((90, headline_y), headline.upper()[:40], fill=(148, 163, 184), font=font_medium)

        badge_y = center_y - 20
        badge_text = highlight.upper()[:24]
        hb = font_huge.getbbox(badge_text or "A")
        badge_h = int(hb[3] - hb[1]) + 44
        star_r = 26
        badge_w = min(max_box_w, 25 + star_r * 2 + 18 + _text_w(draw, badge_text, font_huge) + 30)
        draw.rectangle([80, badge_y, 80 + badge_w, badge_y + badge_h], fill=(15, 23, 42), outline=(245, 158, 11), width=3)
        _draw_star(draw, 105 + star_r, badge_y + badge_h / 2, star_r, fill=(251, 191, 36))
        draw.text((105 + star_r * 2 + 18, badge_y + 22 - hb[1]), badge_text, fill=(251, 191, 36), font=font_huge)

    else:  # quote_box or fallback
        box_y = center_y
        # The quote can be a whole sentence: wrap it (up to 3 lines) inside the frame, growing
        # upward from the box, instead of one line that ran off the edge.
        quote_lines = _wrap(draw, f"“{headline.upper().strip()}”", font_large, (width - 100) - 90, max_lines=3)
        quote_line_h = _text_h(font_large) + 12
        headline_y = center_y - 85 - (len(quote_lines) - 1) * quote_line_h
        for qi, q_line in enumerate(quote_lines):
            draw.text((90, headline_y + qi * quote_line_h), q_line, fill=(203, 213, 225), font=font_large)
        lines = _wrap(draw, highlight.strip(), font_medium, (width - 100) - 120 - 30, max_lines=3)
        line_h = _text_h(font_medium) + 16
        box_h = max(120, len(lines) * line_h + 50)
        draw.rectangle([90, box_y, width - 100, box_y + box_h], fill=(20, 24, 33), outline=(51, 65, 85), width=2)
        for li, line in enumerate(lines):
            draw.text((120, box_y + 25 + li * line_h), line, fill=(254, 243, 199), font=font_medium)

    # Bottom Footer: centred between the footer rule and the frame border so it never
    # touches either line (in landscape the old fixed offset sat on the border).
    footer_text_y = (footer_line_y + (height - margin_x)) // 2 - _text_h(font_small) // 2 - 4
    draw.text((90, footer_text_y), "EDITOR-V1 DIRECT DEPLOYMENT", fill=(71, 85, 105), font=font_small)

    img.save(output_path, quality=95)
    logger.info(f"[motion_cards] Rendered card '{template}' -> {output_path}")
    return output_path
