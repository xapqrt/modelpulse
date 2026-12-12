"""Aggregate runs into results/scoreboard.md: latest score per model plus the
history of scores for drift over time."""

import json
import os


def build(results_dir: str = "results") -> str:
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

    out = ["# Modelpulse scoreboard", "", "| model | latest score | latest run (UTC) | runs |", "|---|---|---|---|"]
    for (model, version, bh), hist in sorted(rows.items()):
        ts, score, passed, n = hist[-1]
        out.append(f"| {model} (battery v{version}, {bh}) | {score:.0%} ({passed}/{n}) | {ts[:16]} | {len(hist)} |")
    out += ["", "## History", ""]
    for (model, version, bh), hist in sorted(rows.items()):
        out.append(f"- {model} v{version} ({bh}): " + ", ".join(f"{ts[:10]}={score:.0%}" for ts, score, _, _ in hist))
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    print(build())
