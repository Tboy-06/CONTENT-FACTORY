import os

from backend.engine.assembler import prune_beat_cache


def test_prune_removes_oldest_until_under_limit(tmp_path):
    for i in range(5):
        p = tmp_path / f"{i}.mp4"
        p.write_bytes(b"x" * 400_000)
        os.utime(p, (1000 + i, 1000 + i))
    (tmp_path / "keep.txt").write_text("not a shot")
    removed = prune_beat_cache(str(tmp_path), max_mb=1.0)  # 1 MB fits two 400 KB files
    assert removed == 3
    assert sorted(p.name for p in tmp_path.iterdir()) == ["3.mp4", "4.mp4", "keep.txt"]


def test_prune_missing_folder_is_harmless(tmp_path):
    assert prune_beat_cache(str(tmp_path / "nope"), max_mb=1) == 0
