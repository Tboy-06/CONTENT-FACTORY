"""The Training page's chart of examples over time.

Rows mostly carry no time of their own, so the studio records the count as it goes:
a point when the count changes (at most once a minute), and one every 10 minutes even
when nothing changes, so a stalled harvester shows as a flat line.
"""
import json

from backend.engine.harvest_history import record


def test_first_call_records_a_point(tmp_path):
    path = str(tmp_path / "h.json")
    pts = record(path, total=100, usable=40, now=1000)
    assert pts == [{"t": 1000, "rows": 100, "usable": 40}]
    assert json.loads(open(path, encoding="utf-8").read())["points"] == pts


def test_a_change_is_recorded_but_not_more_than_once_a_minute(tmp_path):
    path = str(tmp_path / "h.json")
    record(path, total=100, usable=40, now=1000)
    assert len(record(path, total=101, usable=40, now=1030)) == 1   # 30 s later: too soon
    assert len(record(path, total=102, usable=41, now=1061)) == 2   # a minute later: kept
    assert record(path, total=102, usable=41, now=1200)[-1]["rows"] == 102


def test_no_change_still_records_every_ten_minutes(tmp_path):
    path = str(tmp_path / "h.json")
    record(path, total=100, usable=40, now=0)
    assert len(record(path, total=100, usable=40, now=599)) == 1
    pts = record(path, total=100, usable=40, now=600)
    assert [p["t"] for p in pts] == [0, 600]  # the flat stretch is visible


def test_history_is_capped(tmp_path):
    path = str(tmp_path / "h.json")
    for i in range(30):
        pts = record(path, total=i, usable=i, now=i * 600, max_points=10)
    assert len(pts) == 10 and pts[0]["rows"] == 20 and pts[-1]["rows"] == 29


def test_a_damaged_file_starts_over(tmp_path):
    path = tmp_path / "h.json"
    path.write_text("{not json", encoding="utf-8")
    assert record(str(path), total=5, usable=1, now=10) == [{"t": 10, "rows": 5, "usable": 1}]
