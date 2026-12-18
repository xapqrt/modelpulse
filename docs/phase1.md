# modelpulse Phase 1 spec (planner: deepseek-v4.1-flash, Go gateway, effort high, 2026-12-14, cost 0)

## 1. Snapshot schema
Canonical: `results/snapshots/YYYY-MM-DD.jsonl`, one row per model per day.

```json
{"schema_version":1,"snapshot_date":"YYYY-MM-DD","model_id":"...","model_name":"...","family":"...","cohort":true,"cohort_streak_days":3,"free_seen":true,"availability":{"attempted":true,"ok":true,"http_status":200,"latency_ms":123,"checked_at":"ISO8601"},"survival":{"attempted":true,"burst_n":3,"ok":3,"rate_limited":false,"first_429_index":null,"checked_at":"ISO8601"},"battery":{"run":true,"task_set":"v1","tasks_total":6,"tasks_passed":6,"score":1.0,"aborted":null,"per_task":{"h1":true},"started_at":"ISO8601","finished_at":"ISO8601"},"cost_usd":0.0,"billing_source":"openrouter_free","drift":{"prev_date":"YYYY-MM-DD","prev_score":0.8333,"delta":0.1667,"regression":false},"errors":[],"written_at":"ISO8601"}
```

Not-run fields use `run:false` + null scores. `battery.aborted` is set (`rate_limited` or `budget`) when a battery stops early; drift and the 7-day baseline skip partial rows. `billing_source` carries what the calls actually reported (`openrouter_free` | `none` | `unprobed`), and the day aborts on a non-free billing source even at cost 0. Layout: `results/census/YYYY-MM-DD.json`, `results/cohort/state.json`, `results/probes/YYYY-MM-DD.jsonl`, `results/battery/YYYY-MM-DD.jsonl`, `results/snapshots/YYYY-MM-DD.jsonl` (+ `latest.jsonl`).

## 2. Daily operational loop
Driver: `modelpulse/daily.py`; hard ChatCallCounter; no retries/fallbacks; abort if any `cost_usd != 0` or non-free `billing_source`.

1. Census: 1 GET /models, 0 chat -> `results/census/YYYY-MM-DD.json`.
2. Cohort update: 0 calls. Seed `results/cohort/state.json` from the v1 9 models with streak=3; increment on `free_seen`, reset on miss; eligible = streak>=3; cohort = eligible ∩ top-9 decision rank; evict after 3 consecutive misses.
3. Probes: availability on all cohort models (<=9 chat); survival burst 3 with 429 early-stop ONLY on the 4 battery picks (<=12 chat). Subtotal <=21. (Critic fix Dec 18: the full-cohort burst spent <=36 and put the day at the exact 60-call cap with zero slack; the burst stays where the score lands, and pick rotation still gives every model survival coverage on its battery days. Non-pick models record survival attempted:false.)
4. Battery: the 4 cohort models least-recently run, full v1 6-task set each = 24 chat. Subtotal <=45 (15 calls of headroom under the 60-call hard counter).
5. Scoring: score = tasks_passed/6; join probe+battery; verify cost_usd=0 and billing_source=openrouter_free.
6. Snapshot write: 9 rows + `latest.jsonl`.

## 3. Drift metric
`delta_D(m) = S_D - P_D` where `P_D` = the D-1 score if present, else the most recent prior score within 7 days, else null.
`regression = true` iff (`delta <= -1/6` OR (`S_D < 0.5` and `P_D >= 0.5`)) on TWO consecutive run days for the same model; a single-day decline is recorded as delta but never flagged. No prior score -> regression false. (Critic fix, gpt-6-luna 2026-12-14: scores are quantized in 1/6 steps, so any single-day decline can be one-task noise; require the decline to repeat before labeling.)

## 4. Validation plan
Smoke before the first full loop: `--smoke --date=smoke` -> assert 1 census GET, <=5 chat calls, one valid schema row, cost 0, billing openrouter_free, battery score in {0,1}, 429 early-stop path exercised, snapshot written under `results/smoke/`. Smoke model = first free-pool id (big-pickle, mimo-v2.6-flash-free, subq-savant-1.4-free) present in the live census, else the cohort head; cohort[0] is a Go id that 402s (balance-billed) on the regular endpoint, as the Dec 16 smoke proved.
First full run: 1 GET + <=45 chat, expect 9 snapshot rows, 9 availability, <=4 survival (battery picks), 4 models x 6 battery tasks, all cost 0, drift null on day one.

## 5. Risks
1. Paid fallback / billing leak: abort on nonzero cost or non-free billing; no retries or fallbacks; preflight policy check.
2. 429 overrun / partial survival: sequential calls, early-stop on first 429, hard counter; skip battery if counter.left < 24.
3. Cohort churn / sparse battery drift: cap 9 by decision rank, seed streak=3, 7-day last-score drift window; alert if cohort <5 or a model misses battery >7 days.
