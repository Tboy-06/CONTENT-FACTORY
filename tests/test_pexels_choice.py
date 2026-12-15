"""Pexels: pick a clip long enough for the shot, in the smallest file that still fills the frame."""
from backend.engine.visual_cortex import choose_pexels_file


def _f(w, h, link):
    return {"width": w, "height": h, "link": link}


VIDEOS = [
    {"duration": 2, "video_files": [_f(1080, 1920, "short_hd")]},
    {"duration": 12, "video_files": [_f(360, 640, "sd"), _f(2160, 3840, "4k"), _f(1080, 1920, "hd"), _f(1920, 1080, "landscape")]},
    {"duration": 9, "video_files": [_f(720, 1280, "only_720")]},
]


def test_prefers_clips_long_enough_and_full_hd_not_4k():
    assert choose_pexels_file(VIDEOS, pick=0, aspect_ratio="9:16", duration=4.0) == "hd"


def test_pick_moves_to_the_next_long_enough_clip():
    assert choose_pexels_file(VIDEOS, pick=1, aspect_ratio="9:16", duration=4.0) == "only_720"


def test_landscape_frame():
    assert choose_pexels_file(VIDEOS, pick=0, aspect_ratio="16:9", duration=4.0) == "landscape"


def test_short_clips_used_when_nothing_else():
    assert choose_pexels_file(VIDEOS[:1], pick=0, aspect_ratio="9:16", duration=4.0) == "short_hd"
    assert choose_pexels_file([], pick=0, aspect_ratio="9:16", duration=4.0) is None
