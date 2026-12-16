"""Run the battery against one OpenAI-compatible endpoint and record results.

Env: MP_BASE_URL (e.g. https://opencode.ai/inference/go/openai/v1),
MP_API_KEY, MP_MODEL, MP_TASKS (optional comma list to run a subset),
MP_SESSION_LABEL (optional; sends an x-opencode-session header, used by the
OpenCode Go gateway). Results append to results/<model>.jsonl as one JSON line
per run. Cost and billing fields are copied from the response when present so
every recorded run proves it was $0.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from urllib.parse import urlparse

from .battery import BATTERY_VERSION, TASKS, BY_ID, battery_hash, check


def chat(base_url: str, api_key: str, model: str, prompt: str,
         session_label: str | None = None, timeout: int = 180) -> dict:
    body = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "max_tokens": 1000,
    }).encode()
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
               "User-Agent": "modelpulse/0.1"}
    if session_label:
        headers["x-opencode-session"] = session_label
    req = urllib.request.Request(base_url.rstrip("/") + "/chat/completions", data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def run(model: str, tasks=None) -> dict:
    base_url = os.environ["MP_BASE_URL"]
    api_key = os.environ["MP_API_KEY"]
    session_label = os.environ.get("MP_SESSION_LABEL")
    ids = [t.strip() for t in os.environ.get("MP_TASKS", "").split(",") if t.strip()] if tasks is None else list(tasks)
    selected = [BY_ID[i] for i in ids] if ids else TASKS

    results, cost = [], 0.0
    cost_seen, billing = False, set()
    for task in selected:
        last_err = None
        for attempt in (1, 2):
            try:
                r = chat(base_url, api_key, model, task["prompt"], session_label)
                text = r["choices"][0]["message"]["content"] or ""
                usage = r.get("usage") or {}
                c = usage.get("cost")
                if not isinstance(c, (int, float)):
                    c = usage.get("total_cost")  # alternate key some gateways return
                if isinstance(c, (int, float)):
                    cost += c
                    cost_seen = True
                if usage.get("billing_source"):
                    billing.add(str(usage["billing_source"]))
                results.append({"id": task["id"], "ok": check(task, text), "expected": task["expected"],
                                "got": text[:200]})
                last_err = None
                break
            except Exception as e:  # transient network/5xx: one retry
                last_err = f"{type(e).__name__}: {e}"
                if attempt == 1:
                    time.sleep(5)
        if last_err:
            results.append({"id": task["id"], "ok": False, "expected": task["expected"], "error": last_err})

    ok = sum(1 for r in results if r.get("ok"))
    record = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "model": model,
        "endpoint_host": urlparse(base_url).hostname,
        "results": results,
        "n": len(results),
        "passed": ok,
        "score": round(ok / len(results), 4) if results else 0.0,
        "cost": cost if cost_seen else None,  # None = gateway sent no cost field: unknown, never a silent 0
        "billing_source": sorted(billing) or ["unknown"],
        "battery_version": BATTERY_VERSION,
        "battery_hash": battery_hash(),
    }
    os.makedirs("results", exist_ok=True)
    path = f"results/{model.replace('/', '_')}.jsonl"
    with open(path, "a") as f:
        f.write(json.dumps(record) + "\n")
    return record


def main() -> None:
    model = os.environ.get("MP_MODEL")
    if not model:
        print("set MP_MODEL", file=sys.stderr)
        raise SystemExit(2)
    rec = run(model)
    print(json.dumps({"model": rec["model"], "score": rec["score"], "passed": rec["passed"],
                      "n": rec["n"], "cost": rec["cost"]}))


if __name__ == "__main__":
    main()
