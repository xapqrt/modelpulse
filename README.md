# modelpulse

A fixed, deterministic battery that scores LLM endpoints over time, so a silent
model swap behind the same model name shows up as a score change instead of a
surprise. Runs are $0 (free-gateway and subscription-covered models only).

Sister project to [modelwatch](https://github.com/xapqrt/modelwatch): modelwatch
fingerprints *which* model is serving an endpoint from single-token sampling;
modelpulse measures *how well* it behaves, on the same battery, every day.

## Why a fixed battery

Longitudinal evals rot when the tasks change. The battery lives in
`modelpulse/battery.py`, is frozen, and every task is scored by a deterministic
checker (exact match, substring, or numeric extraction) — no LLM judge, no
subjectivity, no drift in the grader. To change the battery, add new task ids;
never edit an existing one.

## Usage

    export MP_BASE_URL=https://opencode.ai/inference/go/openai/v1
    export MP_API_KEY=...        # key with $0 billing on this endpoint
    export MP_SESSION_LABEL=modelpulse   # optional; sent as x-opencode-session
    export MP_MODEL=deepseek-v4.1-flash
    python3 -m modelpulse.runner        # runs the battery, appends results/<model>.jsonl
    python3 -m modelpulse.score         # prints results/scoreboard.md

    python3 -m unittest discover tests  # checker tests, no network

`MP_TASKS=a,b` runs a subset. Every recorded run carries the endpoint host, a
per-run pass/fail per task, an aggregate score, and the billed cost copied from
the response (always 0 for the intended endpoints).

## Battery (v1, frozen)

| id | task | checker |
|---|---|---|
| arith-17x23 | 17 * 23 | numeric = 391 |
| arith-97mod12 | 97 mod 12 | numeric = 1 |
| str-strawberry | count r's in strawberry | numeric = 3 |
| instr-banana | reply with exactly BANANA | exact |
| code-2**10 | print(2**10) output | numeric = 1024 |
| know-capital-australia | capital of Australia | contains Canberra |

Six tasks is deliberately small: the point is a stable daily signal, not
leaderboard coverage. New ids extend it without breaking history.

## Status

Harness built and unit-tested. First end-to-end run recorded on the OpenCode Go
gateway (deepseek-v4.1-flash, cost 0). The daily multi-model run across the free
pool starts when the shared free quota resets.
