"""A quote card keeps the whole quote inside the frame.

Pasted scripts now put the full quote in the card's headline (it used to be three key
words), and the renderer drew it on one line, so a long quote ran off the right edge
(Dec 15: "WE NEVER FOUND THE REST OF I" in a real sample).
"""
from PIL import Image

from backend.engine.motion_cards import render_motion_card

LONG_QUOTE = "WE NEVER FOUND THE REST OF IT, NOT EVEN THE BOW"


def _bright_columns(path, x_from, x_to):
    im = Image.open(path).convert("L")
    w, h = im.size
    px = im.load()
    for x in range(x_from, x_to):
        for y in range(int(h * 0.25), int(h * 0.75)):
            if px[x, y] > 170:  # quote text is near-white; frame lines are dark grey
                return True
    return False


def test_long_quote_stays_inside_the_frame_vertical(tmp_path):
    out = str(tmp_path / "quote_916.png")
    render_motion_card("quote_box", LONG_QUOTE, "- ONE ENGINEER SAID", out, width=1080, height=1920)
    assert not _bright_columns(out, 1080 - 90, 1080)


def test_long_quote_stays_inside_the_frame_horizontal(tmp_path):
    out = str(tmp_path / "quote_169.png")
    render_motion_card("quote_box", LONG_QUOTE + " AND NOBODY ASKED WHY FOR YEARS", "- ONE ENGINEER SAID",
                       out, width=1920, height=1080)
    assert not _bright_columns(out, 1920 - 90, 1920)


def test_whole_quote_is_drawn(tmp_path):
    # Wrapping must not drop the end of the quote: the bottom-most quote line sits lower
    # than a single-line quote would.
    short, long_ = str(tmp_path / "s.png"), str(tmp_path / "l.png")
    render_motion_card("quote_box", "WE NEVER FOUND IT", "- ONE ENGINEER SAID", short)
    render_motion_card("quote_box", LONG_QUOTE, "- ONE ENGINEER SAID", long_)

    def text_rows(path):
        im = Image.open(path).convert("L")
        w, h = im.size
        px = im.load()
        return [y for y in range(int(h * 0.3), int(h * 0.7)) if any(px[x, y] > 170 for x in range(90, w - 100, 3))]
    assert len(text_rows(long_)) > len(text_rows(short))
