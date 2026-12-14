# modelpulse

Free-model longitudinal drift observatory. A daily fixed probe + eval battery run against the free-model pool of an LLM gateway, scored identically every day, published as an open scoreboard.

Measures three things nobody else publishes for free tiers:
1. **Availability** - is the model actually up today, and does it survive a burst (rate-limit survival)
2. **Quality drift** - a fixed deterministic battery (exact-match and unit-test graders, no LLM judge), tracked against each model's own day-1 baseline
3. **Census** - which models the gateway serves, catching silent swaps and removals

Runs at $0 (free gateway quota only). Daily snapshots land in results/ as JSONL; the battery is versioned and hash-pinned so a silent edit can never be read as drift (see modelpulse/battery.py).

## Status
- v0.1 committed: battery v1 (6 tasks), runner, scorer, tests, first run deepseek-v4.1-flash 6/6 at cost 0 (Dec 12).
- Phase 0 in progress: project framing (decision.json), prior-art consolidation (docs/prior-art.md), cohort spec (docs/cohort.md). Planner + critic passes pending.

License: MIT.
