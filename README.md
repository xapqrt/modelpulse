# modelpulse

Free-model longitudinal drift observatory. A daily fixed probe + eval battery run against the free-model pool of an LLM gateway, scored identically every day, published as an open scoreboard.

Measures three things nobody else publishes for free tiers:
1. **Availability** - is the model actually up today, and does it survive a burst (rate-limit survival)
2. **Quality drift** - a fixed deterministic battery (exact-match and unit-test graders, no LLM judge), tracked against each model's own day-1 baseline
3. **Census** - which models the gateway serves, catching silent swaps and removals

Runs at $0 (free gateway quota only). Daily snapshots land in results/ as JSONL; the battery is versioned and hash-pinned so a silent edit can never be read as drift (see modelpulse/battery.py).


## Quickstart

Prereqs: Python 3.10+, an LLM gateway key in the environment (free-tier quota only; modelpulse never calls a paid endpoint). No accounts created by this repo.

Run the daily fixed battery (6 tasks, exact-match and unit-test graders, no LLM judge):

    python -m modelpulse.daily                 # today, all cohort models
    python -m modelpulse.daily --smoke         # 1 model x 1 task, proves the pipeline in ~1 min
    python -m modelpulse.daily --dry-run       # prints the plan, calls nothing
    python -m modelpulse.daily --tasks 2,4     # subset of battery task ids

Daily snapshots append to results/<model>.jsonl as versioned, hash-pinned rows (battery version + task hashes recorded per row, so a silent battery edit can never masquerade as drift).

Roll up the week (mean battery score per model per ISO week, delta vs the prior week; a week without runs shows as a gap, never a zero):

    python -c "from modelpulse.score import write_weekly; print(write_weekly())"
    # writes results/scoreboard_weekly.md, next to the daily scoreboard
    python modelpulse/score.py weekly          # same rollup, printed to stdout

## Weekly scoreboard

 groups every scored run by (model, battery version, battery hash) and ISO week, then reports the mean and the week-over-week delta. The scoreboard example in this repo is generated from real runs, not hand-written:

    results/scoreboard_weekly.md

## Status
- battery v1 (6 deterministic tasks: exact-match + unit-test graders, no LLM judge), runner, daily cohort loop, scorer, offline tests.
- Phase 1 in: availability + rate-limit probe, daily operational loop, snapshot schema, weekly drift scoreboard. First real runs: deepseek-v4.1-flash 6/6 at cost 0 (Dec 12).
- Planner + critic passes pending before the Phase 1 push (critic model differs from the maker per the house rule).

## Quickstart

Point it at any OpenAI-compatible gateway with a free tier; every run records the cost field and refuses to record anything over $0.

```bash
export MP_BASE_URL="https://your-gateway/openai/v1"
export MP_API_KEY="..."            # a free key only
export MP_MODEL="deepseek-v4.1-flash"
export MP_SESSION_LABEL="modelpulse"   # optional; sent as x-opencode-session
python3 -m modelpulse.runner            # full battery vs one model -> results/<model>.jsonl
```

Daily cohort loop (all models the gateway serves, snapshot per day):

```bash
python3 -m modelpulse.daily             # full cohort
python3 -m modelpulse.daily --smoke     # 1 model, hard 5-call cap, validates the pipeline
python3 -m modelpulse.daily --dry-run   # plan + zero API calls
python3 -m modelpulse.daily --tasks arith-17x23,code-2**10 --limit-models 5
```

Scoreboards aggregate results/ into drift tables:

```bash
python3 -m modelpulse.score            # latest score per model (battery version + hash pinned)
python3 -m modelpulse.score weekly     # ISO-week mean per model + delta vs prior week
```

`write_weekly()` also writes `results/scoreboard_weekly.md`. Every battery run carries `BATTERY_VERSION` and a content hash (`battery_hash`), so a silent edit to the battery can never be read as model drift; model keys in the scoreboard carry that `(battery vX, hash)` suffix.

```bash
python3 -m unittest discover tests      # offline: zero API calls
```

License: MIT.
