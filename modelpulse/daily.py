"""modelpulse daily driver (Phase 1, spec: docs/phase1.md).

One pass per day: census -> cohort update -> probes -> battery (4 models
least-recently run) -> scoring -> snapshot write. Hard ChatCallCounter, no
retries, abort if any call reports nonzero cost or a non-free billing source.

Probe budget (critic fix, Dec 18): 1 availability call per cohort model; the
3-call survival burst runs only on the day's battery picks. Worst case
9 + 4*3 + 4*6 = 45 of the 60-call hard counter, 15 calls of headroom for the
shared gateway window; the earlier full-cohort burst design (36 + 24) sat at
the exact cap with zero slack.

Smoke: python -m modelpulse.daily --smoke   (1 model, first battery task, cap 5 calls,
results under results/smoke/, asserts its own invariants)
Dry run: python -m modelpulse.daily --dry-run   (plan only, 0 API calls)
"""

import argparse
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

from . import battery as bat
from . import probes as pr

COHORT_V1 = ["deepseek-v4.1-flash", "glm-5.4", "qwen3.8-max", "gpt-6-luna",
             "grok-4.7", "minimax-m4", "kimi-k3.1-pro", "longcat-2.5",
             "mimo-v2.6-flash"]  # order = decision rank
DAILY_CHAT_BUDGET = 60
SMOKE_CHAT_BUDGET = 5
BATTERY_MODELS = 4
# Free-pool ids (billing openrouter_free on the regular endpoint). The smoke
# prefers one from the live census so a PASS never depends on a paid id: the
# Dec 16 smoke 402'd on cohort[0] (a Go id) on the regular endpoint.
SMOKE_FREE_IDS = ["big-pickle", "mimo-v2.6-flash-free", "subq-savant-1.4-free"]


class BudgetExceeded(Exception):
    pass


class CostLeak(Exception):
    pass


class Counter:
    def __init__(self, cap):
        self.cap = cap
        self.n = 0

    def charge(self, k=1):
        if self.n + k > self.cap:
            raise BudgetExceeded("chat budget %d hit at %d+%d" % (self.cap, self.n, k))
        self.n += k

    @property
    def left(self):
        return self.cap - self.n


def _now():
    return datetime.now(timezone.utc).isoformat()


def chat_counted(base_url, api_key, model, prompt, session_label, counter,
                 max_tokens, timeout=180):
    """One chat call with counter + cost guard. No retries."""
    counter.charge(1)
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}],
                       "temperature": 0, "max_tokens": max_tokens}).encode()
    headers = {"Authorization": "Bearer " + api_key, "Content-Type": "application/json",
               "User-Agent": "modelpulse/0.1"}
    if session_label:
        headers["x-opencode-session"] = session_label
    req = urllib.request.Request(base_url.rstrip("/") + "/chat/completions",
                                 data=body, headers=headers)
    t0 = datetime.now(timezone.utc)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        txt = ""
        try:
            txt = e.read(200).decode("utf-8", "replace")
        except Exception:
            pass
        return {"ok": False, "status": e.code, "error": txt[:180] or "HTTP %d" % e.code,
                "cost": 0.0, "billing_source": "none", "latency_ms": 0, "started_at": t0.isoformat()}
    except Exception as e:
        return {"ok": False, "status": None, "error": "%s: %s" % (type(e).__name__, e),
                "cost": 0.0, "billing_source": "none", "latency_ms": 0, "started_at": t0.isoformat()}
    usage = d.get("usage") or {}
    cost = usage.get("cost", 0) or 0
    billing = usage.get("billing_source", "unknown")
    if isinstance(cost, (int, float)) and cost != 0:
        raise CostLeak("nonzero cost %r from %s" % (cost, model))
    if not d.get("choices"):
        # 200 with an error body (e.g. rate-limit JSON): failed call, not a wrong answer
        return {"ok": False, "status": 200, "error": "no choices in response body",
                "cost": 0.0, "billing_source": "none", "latency_ms": 0, "started_at": t0.isoformat()}
    if billing != "openrouter_free":
        raise CostLeak("non-free billing source %r from %s" % (billing, model))
    text = (d.get("choices") or [{}])[0].get("message", {}).get("content", "") or ""
    try:
        lat = int((datetime.now(timezone.utc) - t0).total_seconds() * 1000)
    except Exception:
        lat = None
    return {"ok": True, "status": 200, "text": text, "cost": cost, "billing_source": billing,
            "latency_ms": lat, "started_at": t0.isoformat()}


def step_census(base_url, api_key, session_label, out_dir, day):
    cen = pr.census(base_url, api_key, session_label)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, day + ".json"), "w") as f:
        json.dump({"ts": _now(), "day": day, "census": cen}, f, indent=1)
    return cen


def load_cohort_state(data_dir):
    p = os.path.join(data_dir, "cohort_state.json")
    if os.path.exists(p):
        with open(p) as f:
            return json.load(f)
    return {"models": {m: {"streak": 3, "misses": 0} for m in COHORT_V1}, "versions": []}


def step_cohort(state, census_ids, data_dir, day):
    """free_seen from census membership; streak++ on seen, reset+misses++ on miss;
    evict after 3 consecutive misses; eligible = streak >= 3; cohort = eligible
    capped at 9 by decision rank."""
    models = state["models"]
    seen = set(census_ids)
    for m in COHORT_V1:
        # a model missing from saved state starts a fresh streak (enters the
        # cohort only after 3 consecutive seen days, per the persistence rule)
        st = models.setdefault(m, {"streak": 0, "misses": 0})
        if m in seen:
            st["streak"] = st.get("streak", 0) + 1
            st["misses"] = 0
        else:
            st["streak"] = 0
            st["misses"] = st.get("misses", 0) + 1
            if st["misses"] >= 3:
                st["evicted"] = True
    eligible = [m for m in COHORT_V1 if not models[m].get("evicted") and models[m]["streak"] >= 3]
    cohort = eligible[:9]
    if state.get("last_cohort") != cohort:
        state.setdefault("versions", []).append({"day": day, "cohort": cohort})
        state["last_cohort"] = cohort
    os.makedirs(data_dir, exist_ok=True)
    with open(os.path.join(data_dir, "cohort_state.json"), "w") as f:
        json.dump(state, f, indent=1)
    return cohort, state


def last_battery_dates(snap_dir):
    """model -> last ISO day it had battery.run true (across snapshots)."""
    last = {}
    if not os.path.isdir(snap_dir):
        return last
    for name in sorted(os.listdir(snap_dir)):
        if not name.endswith(".jsonl") or name == "latest.jsonl":
            continue
        day = name[:-6]
        for line in open(os.path.join(snap_dir, name)):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("battery", {}).get("run"):
                last[r["model_id"]] = day  # later files overwrite = most recent
    return last


def pick_battery_models(cohort, snap_dir, k=BATTERY_MODELS):
    last = last_battery_dates(snap_dir)
    return sorted(cohort, key=lambda m: last.get(m, "0000-00-00"))[:k]


def step_battery(base_url, api_key, session_label, models, task_ids, counter,
                 out_dir, day):
    os.makedirs(out_dir, exist_ok=True)
    rows = []
    for m in models:
        per = []
        aborted = None
        for t in bat.TASKS:
            if task_ids and t["id"] not in task_ids:
                continue
            if counter.left <= 0:
                aborted = "budget"
                break
            r = chat_counted(base_url, api_key, m, t["prompt"], session_label,
                             counter, max_tokens=1000)
            entry = {"id": t["id"], "expected": t["expected"]}
            if r["ok"]:
                entry["ok"] = bool(bat.check(t, r["text"]))
                entry["got"] = r["text"][:200]
            else:
                entry["ok"] = False
                entry["error"] = r.get("error")
                if r.get("status") == 429:
                    aborted = "rate_limited"
            entry["cost"] = r["cost"]
            entry["billing_source"] = r["billing_source"]
            per.append(entry)
            if aborted == "rate_limited":
                break
        passed = sum(1 for e in per if e.get("ok"))
        srcs = sorted({e["billing_source"] for e in per
                       if "error" not in e and e.get("billing_source")})
        rows.append({"model": m, "tasks": per, "n": len(per), "passed": passed,
                     "score": round(passed / len(per), 4) if per else None,
                     "aborted": aborted, "cost": sum(e["cost"] for e in per),
                     "billing_source": srcs[0] if srcs else "none",
                     "battery_version": bat.BATTERY_VERSION, "battery_hash": bat.battery_hash(),
                     "started_at": _now(), "finished_at": _now()})
    with open(os.path.join(out_dir, day + ".jsonl"), "a") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")
    return rows


def prev_score(snap_dir, day, model, window_days=7):
    """Most recent prior battery score for model within window_days before day."""
    try:
        d = datetime.strptime(day, "%Y-%m-%d").date()
    except ValueError:
        return None, None
    for i in range(1, window_days + 1):
        pd = (d - timedelta(days=i)).isoformat()
        p = os.path.join(snap_dir, pd + ".jsonl")
        if not os.path.exists(p):
            continue
        for line in open(p):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if (r.get("model_id") == model and r.get("battery", {}).get("run")
                    and not r.get("battery", {}).get("aborted")):
                return pd, r["battery"].get("score")
    return None, None


def load_json_state(path, default):
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return default


def step_drift(state, snap_dir, day, rows, data_dir):
    """delta + regression per critic fix: a decline (delta <= -1/6, or score
    crossing below 0.5) counts only when it repeats on the next run day."""
    out = {}
    try:
        d = datetime.strptime(day, "%Y-%m-%d").date()
    except ValueError:
        d = None
    for row in rows:
        m = row["model"]
        s = row["score"]
        if s is None or row.get("aborted"):
            continue  # partial run (429/budget) is not a score measurement
        pday, p = prev_score(snap_dir, day, m)
        delta = None if p is None else round(s - p, 4)
        decline = False
        regression = False
        if delta is not None and pday and d:
            pd_date = datetime.strptime(pday, "%Y-%m-%d").date()
            adjacent = (d - pd_date).days <= 1
            drop = delta <= -1.0 / 6 + 1e-4 or (s < 0.5 and p >= 0.5)  # epsilon: a 1-task drop rounds to -0.1666
            prev_flag = state.get(m, {}).get("decline_day") == pday
            decline = bool(drop and adjacent)
            regression = bool(decline and prev_flag)
        st = state.setdefault(m, {})
        if decline:
            st["decline_day"] = day
        elif d:
            st.pop("decline_day", None)
        out[m] = {"prev_date": pday, "prev_score": p, "delta": delta, "regression": regression}
    os.makedirs(data_dir, exist_ok=True)
    with open(os.path.join(data_dir, "drift_state.json"), "w") as f:
        json.dump(state, f, indent=1)
    return out


def write_snapshot(snap_dir, day, cohort, probe_rows, battery_rows, drift, errors, smoke=False):
    os.makedirs(snap_dir, exist_ok=True)
    bmap = {r["model"]: r for r in battery_rows}
    pmap = {}
    for prow in probe_rows:
        pmap.setdefault(prow["model"], prow)
    lines = []
    for m in cohort:
        av = (pmap.get(m) or {}).get("availability")
        sv = (pmap.get(m) or {}).get("survival")
        b = bmap.get(m)
        row = {
            "schema_version": 1, "snapshot_date": day, "model_id": m, "cohort": True,
            "availability": {
                "attempted": av is not None,
                "ok": bool(av.get("ok")) if av else None,
                "http_status": av.get("status") if av else None,
                "latency_ms": int(av["latency_s"] * 1000) if av and av.get("latency_s") is not None else None,
                "checked_at": _now() if av else None,
            },
            "survival": {
                "attempted": bool(sv) and not sv.get("skipped"),
                "burst_n": sv.get("burst") if sv else None,
                "ok": sv.get("finished") if sv else None,
                "rate_limited": bool(sv.get("http_429")) if sv else None,
                "checked_at": _now() if sv else None,
            },
            "battery": {
                "run": b is not None, "task_set": "v1",
                "tasks_total": b["n"] if b else 0,
                "tasks_passed": b["passed"] if b else 0,
                "score": b["score"] if b else None,
                "aborted": b.get("aborted") if b else None,
                "started_at": b["started_at"] if b else None,
                "finished_at": b["finished_at"] if b else None,
            },
            "cost_usd": (b["cost"] if b else 0.0),
            "billing_source": (b.get("billing_source") if b else "unprobed"),
            "drift": {"prev_date": drift.get(m, {}).get("prev_date"),
                      "prev_score": drift.get(m, {}).get("prev_score"),
                      "delta": drift.get(m, {}).get("delta"),
                      "regression": drift.get(m, {}).get("regression", False)},
            "errors": errors.get(m, []),
            "written_at": _now(),
        }
        lines.append(json.dumps(row))
    if smoke:
        path = os.path.join(snap_dir, "smoke", day + ".jsonl")
    else:
        path = os.path.join(snap_dir, day + ".jsonl")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")
    if not smoke:
        with open(os.path.join(snap_dir, "latest.jsonl"), "w") as f:
            f.write("\n".join(lines) + "\n")
    return path


def pick_smoke_model(census_ids, cohort):
    """Smoke = 1 model x 1 task. Prefer a free-pool id the live census serves;
    fall back to the cohort head when none is listed."""
    free = next((m for m in SMOKE_FREE_IDS if m in census_ids), None)
    return [free] if free else cohort[:1]


def run_daily(date=None, smoke=False, limit_models=None, task_ids=None, dry_run=False,
              root=None):
    root = root or os.getcwd()
    os.chdir(root)
    base_url = os.environ.get("MP_BASE_URL")
    api_key = os.environ.get("MP_API_KEY")
    if not dry_run and (not base_url or not api_key):
        raise KeyError("MP_BASE_URL and MP_API_KEY are required unless --dry-run")
    session_label = os.environ.get("MP_SESSION_LABEL", "modelpulse-daily")
    day = date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if smoke and not task_ids:
        task_ids = [bat.TASKS[0]["id"]]  # smoke = 1 model x 1 task (README promise); the stale docstring said h1, which no longer exists
    cap = SMOKE_CHAT_BUDGET if smoke else DAILY_CHAT_BUDGET
    counter = Counter(cap)
    report = {"day": day, "smoke": smoke, "chat_calls": 0, "aborted": None}

    if dry_run:
        # plan only: read last-known cohort state without simulating a miss day
        state = load_json_state(os.path.join(root, "data", "cohort_state.json"),
                                {"models": {m: {"streak": 3, "misses": 0} for m in COHORT_V1},
                                 "versions": []})
        cohort = [m for m in COHORT_V1
                  if not state["models"].get(m, {}).get("evicted")
                  and state["models"].get(m, {}).get("streak", 0) >= 3][:9]
        picks = pick_battery_models(cohort, os.path.join(root, "results", "snapshots"))
        report.update({"plan_only": True, "cohort": cohort, "battery_models": picks,
                       "chat_budget": cap,
                       "probes_calls": len(cohort) + 3 * len(picks),  # 1 availability per cohort model + 3-burst per battery pick
                       "battery_calls": 6 * len(picks)})
        return report

    cen = step_census(base_url, api_key, session_label, os.path.join(root, "results", "census"), day)
    report["census_models"] = len(cen.get("models", []))
    if not cen.get("ok"):
        report["aborted"] = "census failed: %s" % cen.get("error")
        return report

    data_dir = os.path.join(root, "data")
    state = load_json_state(os.path.join(data_dir, "cohort_state.json"),
                            {"models": {m: {"streak": 3, "misses": 0} for m in COHORT_V1},
                             "versions": []})
    cohort, state = step_cohort(state, cen.get("models", []), data_dir, day)
    if smoke:
        cohort = pick_smoke_model(cen.get("models", []), cohort)
    elif limit_models:
        cohort = cohort[:limit_models]
    report["cohort"] = cohort

    # probes: availability 1 call per cohort model (the daily up/down signal for
    # the whole cohort); the 3-call survival burst only on the day's battery picks,
    # where the score and the burst land on the same models. Counted honestly.
    snap_dir = os.path.join(root, "results", "snapshots")
    picks = pick_battery_models(cohort, snap_dir)
    probe_rows, errors = [], {}
    for m in cohort:
        av = pr.availability_probe(base_url, api_key, m, session_label)
        counter.charge(1)
        if av.get("cost", 0) not in (0, None):
            raise CostLeak("availability probe nonzero cost %s" % m)
        if av.get("ok") and av.get("billing_source") not in (None, "openrouter_free"):
            raise CostLeak("availability probe non-free billing source %s" % m)
        sv = (pr.survival_probe(base_url, api_key, m, session_label)
              if (av["ok"] and m in picks) else
              {"skipped": True, "reason": "not a battery pick today" if av["ok"] else "availability failed"})
        if not sv.get("skipped"):
            counter.charge(len(sv.get("calls", [])))
            for c in sv.get("calls", []):
                if c.get("cost", 0) not in (0, None):
                    raise CostLeak("survival probe nonzero cost %s" % m)
        probe_rows.append({"model": m, "availability": av, "survival": sv})
        if not av["ok"]:
            errors.setdefault(m, []).append("availability %s" % av.get("error", "")[:120])
    report["probes"] = {r["model"]: {"up": r["availability"].get("ok"),
                                     "survived": (r["survival"] or {}).get("survived_all")}
                        for r in probe_rows}

    # battery: the 4 cohort models least-recently run; skip if budget is short
    needed = len(picks) * len(task_ids or bat.TASKS)
    if counter.left < needed:
        report["battery_skipped"] = "budget: %d left < %d needed" % (counter.left, needed)
        battery_rows = []
    else:
        battery_rows = step_battery(base_url, api_key, session_label, picks, task_ids,
                                    counter, os.path.join(root, "results", "battery"), day)
    report["battery"] = [{"model": r["model"], "score": r["score"], "aborted": r["aborted"]}
                         for r in battery_rows]

    drift_state = load_json_state(os.path.join(data_dir, "drift_state.json"), {})
    drift = step_drift(drift_state, snap_dir, day, battery_rows, data_dir)
    for r in battery_rows:
        if r["cost"] != 0:
            raise CostLeak("battery nonzero cost %s" % r["model"])
    path = write_snapshot(snap_dir, day, cohort, probe_rows, battery_rows, drift,
                          errors, smoke=smoke)
    report["chat_calls"] = counter.n
    report["snapshot"] = path
    if smoke:
        validate_smoke(report, path, cohort)
    return report


def validate_smoke(report, path, cohort):
    rows = [json.loads(l) for l in open(path) if l.strip()]
    assert len(rows) == len(cohort), "smoke rows != cohort"
    assert report["chat_calls"] <= SMOKE_CHAT_BUDGET, "smoke blew the 5-call cap"
    for r in rows:
        assert r["schema_version"] == 1 and r["cost_usd"] == 0.0
        if r["battery"]["run"]:
            assert r["battery"]["score"] in (0.0, 1.0), "single-task smoke score must be 0 or 1"
            assert r["billing_source"] == "openrouter_free"
    report["smoke_valid"] = True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--limit-models", type=int)
    ap.add_argument("--tasks")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    task_ids = [t.strip() for t in a.tasks.split(",")] if a.tasks else None
    rep = run_daily(date=a.date, smoke=a.smoke, limit_models=a.limit_models,
                    task_ids=task_ids, dry_run=a.dry_run)
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
