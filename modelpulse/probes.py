"""Availability + rate-limit probes for modelpulse.

Two probe kinds per model per day (call budget per cohort model: 1 availability call + up to 3 survival burst calls, 4 worst case):
  1. availability probe: one tiny identity call ("Reply with exactly OK.")
     -> status ok|error, latency, the response body shape
  2. survival probe: a burst of 3 back-to-back tiny calls with no gap
     -> how many completed vs 429/5xx (rate-limit survival)

Everything appends one JSON line per model per day to results/probes/YYYY-MM-DD.jsonl
with the same $0-provenance fields as the battery runner. The models-list census
costs one GET /models call and is recorded once per day.
"""

import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

AVAILABILITY_PROMPT = "Reply with exactly OK."
SURVIVAL_BURST = 3
PROBE_VERSION = 1


def _headers(api_key: str, session_label: str | None) -> dict:
    h = {"Authorization": "Bearer " + api_key,
         "Content-Type": "application/json",
         "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"}
    if session_label:
        h["x-opencode-session"] = session_label
    return h


def census(base_url: str, api_key: str, session_label: str | None = None) -> dict:
    """One GET /models call: which chat models does the gateway serve today."""
    url = base_url.rstrip("/") + "/models"
    req = urllib.request.Request(url, headers=_headers(api_key, session_label))
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            ids = [m["id"] for m in json.load(r).get("data", [])]
        return {"ok": True, "models": sorted(ids)}
    except Exception as e:
        return {"ok": False, "error": "%s: %s" % (type(e).__name__, e)}


def _chat(base_url: str, api_key: str, model: str, prompt: str,
          session_label: str | None, timeout: int = 60) -> dict:
    body = json.dumps({"model": model,
                       "messages": [{"role": "user", "content": prompt}],
                       "max_tokens": 10}).encode()
    req = urllib.request.Request(base_url.rstrip("/") + "/chat/completions",
                                 data=body, headers=_headers(api_key, session_label))
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.load(r)
            usage = d.get("usage", {})
            return {"ok": True, "status": 200, "latency_s": round(time.time() - t0, 3),
                    "reply": (d.get("choices") or [{}])[0].get("message", {}).get("content", "")[:60],
                    "cost": usage.get("total_cost", 0), "billing_source": usage.get("billing_source", "unknown")}
    except urllib.error.HTTPError as e:
        body_txt = ""
        try:
            body_txt = e.read(300).decode("utf-8", "replace")
        except Exception:
            pass
        return {"ok": False, "status": e.code, "latency_s": round(time.time() - t0, 3),
                "error": body_txt[:200] or "HTTP %d" % e.code}
    except Exception as e:
        return {"ok": False, "status": None, "latency_s": round(time.time() - t0, 3),
                "error": "%s: %s" % (type(e).__name__, e)}


def availability_probe(base_url: str, api_key: str, model: str,
                       session_label: str | None = None) -> dict:
    return _chat(base_url, api_key, model, AVAILABILITY_PROMPT, session_label)


def survival_probe(base_url: str, api_key: str, model: str,
                   session_label: str | None = None, burst: int = SURVIVAL_BURST) -> dict:
    """Burst of `burst` tiny back-to-back calls; rate-limit survival = finished / attempted."""
    calls = []
    for i in range(burst):
        r = _chat(base_url, api_key, model, AVAILABILITY_PROMPT, session_label, timeout=30)
        calls.append({"i": i, "ok": r["ok"], "status": r.get("status"),
                      "latency_s": r.get("latency_s")})
        if not r["ok"] and r.get("status") == 429:
            break  # first 429 ends the burst; that IS the measurement
    finished = sum(1 for c in calls if c["ok"])
    four29 = sum(1 for c in calls if c.get("status") == 429)
    return {"burst": burst, "calls": calls, "finished": finished, "http_429": four29,
            "survived_all": finished == burst}


def run_probe_set(base_url: str, api_key: str, models: list[str],
                  session_label: str | None = "modelpulse-probe",
                  out_dir: str = "results/probes") -> dict:
    """Census + availability + survival for each model; appends the day file."""
    os.makedirs(out_dir, exist_ok=True)
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    path = os.path.join(out_dir, day + ".jsonl")
    cen = census(base_url, api_key, session_label)
    rows = [{"ts": datetime.now(timezone.utc).isoformat(), "kind": "census", "result": cen}]
    summary = {"census_models": len(cen.get("models", [])), "probed": 0, "up": 0, "survived_all": 0}
    for m in models:
        av = availability_probe(base_url, api_key, m, session_label)
        sv = survival_probe(base_url, api_key, m, session_label) if av["ok"] else {"skipped": True}
        row = {"ts": datetime.now(timezone.utc).isoformat(), "kind": "probe", "model": m,
               "availability": av, "survival": sv}
        rows.append(row)
        summary["probed"] += 1
        if av["ok"]:
            summary["up"] += 1
        if sv.get("survived_all"):
            summary["survived_all"] += 1
    with open(path, "a") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")
    return {"day": day, "path": path, "summary": summary}
