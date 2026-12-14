# First real snapshot day - runbook (modelpulse)

Written Dec 14 from the real module surface (daily.py argparse: --date, --smoke,
--limit-models, --tasks, --dry-run; score.py: build/build_weekly/write_weekly; stdlib-only imports,
no venv needed for the driver). Goal: turn the pushed Phase 1 code into the first scoreboard data
point, in one window, $0 only.

## Preconditions
1. CRITIC VERDICT on the pushed Phase 1 commits (b30f7a0..629c471) is logged run='critic' with
   critic=<model>; any blocking fix is committed BEFORE the snapshot runs (the snapshot's numbers
   must come from reviewed code). Maker was deepseek-v4.1-flash; critic = big-pickle (free pool)
   or gpt-6-luna on the Go gateway (different family, billed cost 0, verified pattern from Dec 13).
2. A live LLM pool: free pool (regular gateway) or Go gateway. If both 429: run='deferred' with the
   reset time; the snapshot day moves to the next window. Never the regular gateway for paid ids.

## Steps
1. Smoke first: `python3 -m modelpulse.daily --smoke` (docstring: 1 model, task h1, cap 5 calls).
   Check the results/<model>.jsonl row appended and the assert cost_usd == 0.0 holds. If the smoke
   errors, fix before the full run; do not push broken code into the first data point.
2. Full daily run: `python3 -m modelpulse.daily --date YYYY-MM-DD` (UTC date). Writes
   results/snapshots/<date>.json, schema_version=1 with availability / survival / battery /
   cost_usd / billing_source / drift / errors. Probes: census GET /models; availability probe
   "Reply with exactly OK." (max_tokens 10); SURVIVAL_BURST 3, first 429 ends the burst.
3. Scoreboard: `python3 -m modelpulse.score weekly` (build_weekly + write_weekly ->
   results/scoreboard_weekly.md; week = ISO week mean + delta vs prior week).
4. Commit results/ + any doc fixes (git identity user.name Vivaan,
   user.email xapqrt@users.noreply.github.com). Secret-scan the diff. Push (the critic verdict
   from precondition 1 covers the code; results files are data).
5. Log: run_log run='snapshot-day' row + Notion day-page bullet with the drift numbers.

## Failure paths
- Any 429 mid-run: daily.py records errors per probe in the snapshot row; re-run only after the
  pool resets, never retry inside the window (quota discipline).
- cost_usd != 0.0 assert fires: STOP, investigate billing_source before any further call. $0 only.
