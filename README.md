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
    python -m modelpulse.daily --tasks arith-17x23,code-2**10     # subset of battery task ids

Daily snapshots append to results/<model>.jsonl as versioned, hash-pinned rows (battery version + task hashes recorded per row, so a silent battery edit can never masquerade as drift).

Roll up the week (mean battery score per model per ISO week, delta vs the prior week; a week without runs shows as a gap, never a zero):

    python -c "from modelpulse.score import write_weekly; print(write_weekly())"
    # writes results/scoreboard_weekly.md, next to the daily scoreboard
    python -m modelpulse.score                # daily scoreboard: latest score per model (version+hash pinned)
    python -m modelpulse.score weekly         # same rollup, printed to stdout

Offline tests (zero API calls):

    python -m unittest discover tests

## Results format

Two record types, both JSONL (one JSON object per line), both recording the cost
field copied from the response so a run can never hide a non-zero spend.

`results/<model>.jsonl` (runner, one line per battery run):

| field | meaning |
| --- | --- |
| ts | UTC timestamp of the run |
| model | model id sent to the gateway |
| endpoint_host | host of MP_BASE_URL |
| results | per-task list: `{id, ok, expected, got}` |
| n / passed / score | tasks run, tasks passed, passed/n |
| cost | copied from the response; a non-zero value is recorded, never hidden |
| battery_version, battery_hash | battery identity; rows from before versioning lack them |

Daily snapshot (`results/snapshots/<day>.jsonl`, mirrored to `results/snapshots/latest.jsonl`,
one line per cohort model, `schema_version: 1`):

| field | meaning |
| --- | --- |
| snapshot_date, model_id, cohort | day, model, always true in the cohort loop |
| availability | probed: ok, http_status, latency_ms, checked_at |
| survival | burst probe: burst_n, ok, rate_limited (http 429), checked_at |
| battery | run, task_set (v1), tasks_total, tasks_passed, score, started/finished_at |
| cost_usd | enforced 0.0; validate_smoke refuses anything else |
| billing_source | openrouter_free or unprobed |
| drift | prev_date, prev_score, delta vs the prior scored day, regression flag |
| errors, written_at | per-model errors from the loop, write timestamp |

The scorer (`modelpulse/score.py`) reads `results/*.jsonl`; `build_weekly()`
groups rows by (model, battery_version, battery_hash) and ISO week.

## Probes

`modelpulse/probes.py` (PROBE_VERSION 1) answers one operational question per
model per day: is it serving, and does it survive a small burst? The probe
budget is 2 chat calls per cohort model, plus one `GET /models` census per day.

**Availability probe.** One tiny identity call ("Reply with exactly OK.",
`max_tokens: 10`). On success it records status 200, the latency in seconds,
the first 60 characters of the reply, and the cost fields (`cost`,
`billing_source`) copied from the response. An HTTP error records the status
code and the first 200 characters of the error body; anything else records the
exception. A model that fails here is probed no further that day.

**Rate-limit survival probe.** A burst of 3 (`SURVIVAL_BURST`) back-to-back
tiny calls with no gap between them. The first 429 ends the burst - that is
the measurement, not a failure to complete: the row records how many of the 3
calls finished before the limit hit. Fields: `burst`, `calls` (one entry per
call with `i`, `ok`, `status`, `latency_s`), `finished`, `http_429`,
`survived_all` (true only when every call in the burst finished).

**run_probe_set(base_url, api_key, models, session_label="modelpulse-probe",
out_dir="results/probes")** runs the census once, then availability + survival
for each model, and appends the day file `results/probes/YYYY-MM-DD.jsonl`:
one `kind: census` row (the sorted list of chat model ids the gateway serves
today) followed by one `kind: probe` row per model with its `availability` and
`survival` results. The returned summary carries `census_models`, `probed`,
`up`, `survived_all`.

The daily loop reads these rows and folds their availability and survival
fields into the snapshot row for each model (see Results format), so the
scoreboard shows whether a score came from a model that was actually serving
that day.

## Weekly scoreboard

 groups every scored run by (model, battery version, battery hash) and ISO week, then reports the mean and the week-over-week delta. The scoreboard example in this repo is generated from real runs, not hand-written:

    results/scoreboard_weekly.md


## Results data dictionary

One JSON row per run, appended to results/<model>.jsonl. Fields, as written by modelpulse/runner.py and read by score.load_rows:

- ts: UTC timestamp of the run.
- model: the gateway model id probed.
- endpoint_host: which gateway served it (provenance for the $0 claim).
- results: per-task list; each item has id (battery task id), ok (bool), expected, got.
- n: number of tasks run; passed: how many graded ok; score: passed / n.
- cost: recorded cost of the run (0.0 on every row; every recorded run proves it was $0).
- battery_version / battery_hash: battery pinning. Rows written before battery pinning carry neither field and are keyed as version "unversioned" by the loaders; a silent battery edit can never be read as drift because the hash changes the grouping key.

Example row (real, deepseek-v4.1-flash, Dec 12):

    {"ts": "2026-12-12T15:17:50+00:00", "model": "deepseek-v4.1-flash", "endpoint_host": "opencode.ai", "results": [{"id": "arith-17x23", "ok": true, "expected": "391", "got": "391"}, ...], "n": 6, "passed": 6, "score": 1.0, "cost": 0.0}

## Status
- battery v1 (6 deterministic tasks: exact-match + unit-test graders, no LLM judge), runner, daily cohort loop, scorer, offline tests.
- Phase 1 in: availability + rate-limit probe, daily operational loop, snapshot schema, weekly drift scoreboard. First real runs: deepseek-v4.1-flash 6/6 at cost 0 (Dec 12).
- Planner + critic passes pending before the Phase 1 push (critic model differs from the maker per the house rule).

License: MIT.
