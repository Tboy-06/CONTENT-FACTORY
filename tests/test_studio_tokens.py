"""The studio's colours stay readable and neutral (docs/superpowers/specs/2026-12-15-studio-edit-suite-design.md).

Reads frontend/src/styles/tokens.css, so a later edit cannot quietly drop text below
4.5:1 contrast, put white on a light accent, or tint the grey surfaces.
"""
import re
from pathlib import Path

import pytest

TOKENS = Path(__file__).resolve().parents[1] / "frontend" / "src" / "styles" / "tokens.css"


def _block(css: str, selector: str) -> dict:
    m = re.search(re.escape(selector) + r"\s*\{(.*?)\n\}", css, re.S)
    assert m, f"{selector} block not found"
    return dict(re.findall(r"--([\w-]+):\s*([^;]+);", m.group(1)))


def _modes():
    css = TOKENS.read_text(encoding="utf-8")
    dark = _block(css, ":root")
    light = {**dark, **_block(css, ':root[data-studio-mode="light-glass"]')}
    return {"dark": dark, "light": light}


def _rgb(value: str):
    value = value.strip()
    assert re.fullmatch(r"#[0-9a-fA-F]{6}", value), f"expected a hex colour, got {value}"
    return tuple(int(value[i:i + 2], 16) for i in (1, 3, 5))


def _lum(rgb):
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.mark.parametrize("mode", ["dark", "light"])
def test_text_and_accent_contrast(mode):
    t = _modes()[mode]
    for surface in ("gl", "page", "gl2"):
        for text in ("tx", "mu", "faint", "ac-text"):
            ratio = _contrast(_rgb(t[text]), _rgb(t[surface]))
            assert ratio >= 4.5, f"{mode}: --{text} on --{surface} is {ratio:.2f}:1"
    white_on_accent = _contrast((255, 255, 255), _rgb(t["ac"]))
    assert white_on_accent >= 4.5, f"{mode}: white on --ac is {white_on_accent:.2f}:1"


@pytest.mark.parametrize("mode", ["dark", "light"])
def test_surfaces_are_neutral(mode):
    # An edit suite is neutral grey so the picture is judged truly: no blue or warm tint.
    t = _modes()[mode]
    for name in ("bg", "page", "gl", "gl2"):
        r, g, b = _rgb(t[name])
        assert max(r, g, b) - min(r, g, b) <= 3, f"{mode}: --{name} {t[name]} is tinted"


def test_display_font_is_segoe_ui():
    # The owner found Bahnschrift (narrow, DIN-style) odd to read; headings use Windows'
    # own UI face, at its normal width.
    css = TOKENS.read_text(encoding="utf-8")
    m = re.search(r"--font-display:\s*([^;]+);", css)
    assert m and m.group(1).strip().startswith('"Segoe UI Variable Display"')
    assert "Bahnschrift" not in css
    stretch = re.search(r"--display-stretch:\s*([^;]+);", css)
    assert stretch is None or stretch.group(1).strip() == "100%"  # normal width, not narrowed


def test_accent_is_teal():
    t = _modes()["dark"]
    r, g, b = _rgb(t["ac"])
    assert g > r + 60 and b > r + 60 and abs(g - b) <= 12, f"--ac {t['ac']} is not teal"


# ---- Glass (15 Dec, the owner asked for a glassy look) ----------------------------

def _rgba(value: str):
    m = re.fullmatch(r"rgba\(\s*(\d+),\s*(\d+),\s*(\d+),\s*([\d.]+)\s*\)", value.strip())
    assert m, f"expected rgba(), got {value}"
    return tuple(int(m.group(i)) for i in (1, 2, 3)), float(m.group(4))


def _over(glass, backdrop):
    (r, g, b), a = glass
    return tuple(round(a * c + (1 - a) * d) for c, d in zip((r, g, b), backdrop))


@pytest.mark.parametrize("mode", ["dark", "light"])
def test_text_stays_readable_on_glass_over_every_backdrop_colour(mode):
    # Glass lets the backdrop through; the brightest colour behind a panel must not
    # pull any text below 4.5:1.
    t = _modes()[mode]
    glass = _rgba(t["glass"])
    for under in ("backdrop", "bloom-1", "bloom-2"):
        surface = _over(glass, _rgb(t[under]))
        for text in ("tx", "mu", "faint"):
            ratio = _contrast(_rgb(t[text]), surface)
            assert ratio >= 4.5, f"{mode}: --{text} on glass over --{under} is {ratio:.2f}:1"


def test_glass_has_a_solid_fallback():
    css = TOKENS.read_text(encoding="utf-8")
    assert "backdrop-filter" in css
    assert re.search(r"@supports not \(\(backdrop-filter", css), "no fallback where blur is unsupported"
