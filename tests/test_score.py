"""Offline tests for modelpulse.score (0 API calls, fixture jsonl only)."""
import json, os, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from modelpulse import score

def _mk(results, model, entries):
    with open(os.path.join(results, model + ".jsonl"), "w") as f:
        for e in entries:
            f.write(json.dumps(e) + "\n")

def _e(ts, score_v, n=6):
    return {"ts": ts, "score": score_v, "passed": None if score_v is None else round(score_v * n), "n": n,
            "battery_version": 1, "battery_hash": "abc123def4567890"}

def test_load_rows_groups_by_battery():
    tmp = tempfile.mkdtemp()
    _mk(tmp, "m1", [_e("2026-12-01T05:00:00+00:00", 0.5)])
    _mk(tmp, "m1", [_e("2026-12-08T05:00:00+00:00", 0.8)])  # overwritten file? no: two files same name -> use load directly
    rows = score.load_rows(tmp)
    assert list(rows) == [("m1", "1", "abc123def4567890")], rows

def test_weekly_two_weeks_delta():
    tmp = tempfile.mkdtemp()
    _mk(tmp, "m1", [_e("2026-12-01T05:00:00+00:00", 0.5),
                    _e("2026-12-02T05:00:00+00:00", 0.7),
                    _e("2026-12-09T05:00:00+00:00", 1.0)])
    out = score.build_weekly(tmp)
    # Dec 1-2 2026 = ISO week 49; Dec 9 = week 50
    assert "2026-W49" in out and "2026-W50" in out, out
    # week 49 mean = 0.6 -> 60%; week 50 = 100%; delta +40%
    assert "| 60% |" in out and "| 100% |" in out and "+40%" in out, out

def test_weekly_skips_null_scores_and_gap_weeks():
    tmp = tempfile.mkdtemp()
    _mk(tmp, "m2", [_e("2026-12-01T05:00:00+00:00", 0.5),
                     _e("2026-12-05T05:00:00+00:00", None),
                     _e("2026-12-22T05:00:00+00:00", 0.25)])  # W51 gap, W52 run
    out = score.build_weekly(tmp)
    assert "W50" not in out and "W51" not in out, out
    assert "2026-W52" in out and "| 25% |" in out, out

def test_write_weekly_creates_file():
    tmp = tempfile.mkdtemp()
    _mk(tmp, "m1", [_e("2026-12-09T05:00:00+00:00", 1.0)])
    p = score.write_weekly(tmp)
    assert p.endswith("scoreboard_weekly.md") and os.path.exists(p)
    assert "Modelpulse weekly scoreboard" in open(p).read()

if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
        print("PASS", fn.__name__)
    print("ALL %d TESTS PASS (0 API calls)" % len(fns))
