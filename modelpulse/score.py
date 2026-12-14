"""Aggregate runs into results/scoreboard.md: latest score per model plus the
history of scores for drift over time."""

import datetime
import json
import os
import sys


def load_rows(results_dir: str = "results") -> dict:
    """(model, battery_version, battery_hash) -> [(ts, score, passed, n), ...]."""
    rows = {}
    for name in sorted(os.listdir(results_dir)):
        if not name.endswith(".jsonl"):
            continue
        model = name[:-6]
        for line in open(os.path.join(results_dir, name)):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            version = str(r.get("battery_version", "unversioned"))
            bh = str(r.get("battery_hash", ""))
            rows.setdefault((model, version, bh), []).append((r["ts"], r["score"], r.get("passed"), r.get("n")))
    return rows


def build(results_dir: str = "results") -> str:
    rows = load_rows(results_dir)

    out = ["# Modelpulse scoreboard", "", "| model | latest score | latest run (UTC) | runs |", "|---|---|---|---|"]
    for (model, version, bh), hist in sorted(rows.items()):
        ts, score, passed, n = hist[-1]
        out.append(f"| {model} (battery v{version}, {bh}) | {score:.0%} ({passed}/{n}) | {ts[:16]} | {len(hist)} |")
    out += ["", "## History", ""]
    for (model, version, bh), hist in sorted(rows.items()):
        out.append(f"- {model} v{version} ({bh}): " + ", ".join(f"{ts[:10]}={score:.0%}" for ts, score, _, _ in hist))
    return "\n".join(out) + "\n"




def _week(ts: str) -> str:
    """ISO week label for a run timestamp (first 10 chars must be YYYY-MM-DD)."""
    d = datetime.date.fromisoformat(str(ts)[:10])
    y, w, _ = d.isocalendar()
    return f"{y}-W{w:02d}"


def build_weekly(results_dir: str = "results") -> str:
    """Weekly drift rollup: mean battery score per (model, battery) per ISO
    week, plus the delta against that key's prior week. A week without runs
    shows as a gap, never a zero."""
    rows = load_rows(results_dir)
    out = ["# Modelpulse weekly scoreboard", "",
           "| model | week | runs | mean score | delta vs prior week |",
           "|---|---|---|---|---|"]
    for (model, version, bh), hist in sorted(rows.items()):
        weeks = {}
        for ts, score, _passed, _n in hist:
            if score is None:
                continue
            weeks.setdefault(_week(ts), []).append(score)
        prev = None
        for wk in sorted(weeks):
            scores = weeks[wk]
            mean = sum(scores) / len(scores)
            delta = "" if prev is None else f"{(mean - prev):+.0%}"
            out.append(f"| {model} (v{version}, {bh[:8]}) | {wk} | {len(scores)} | "
                       f"{mean:.0%} | {delta} |")
            prev = mean
    return "\n".join(out) + "\n"


def write_weekly(results_dir: str = "results", path: str | None = None) -> str:
    """Write the weekly scoreboard next to the daily one (results/scoreboard_weekly.md)."""
    path = path or os.path.join(results_dir, "scoreboard_weekly.md")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w") as f:
        f.write(build_weekly(results_dir))
    return path


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "daily"
    print(build_weekly() if mode == "weekly" else build())
