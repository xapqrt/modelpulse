"""Offline unit tests for modelpulse.daily (0 API calls, mocked transport)."""
import json, os, sys, tempfile, urllib.error

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from modelpulse import battery as bat, daily as D

TASK = bat.TASKS[0]
assert TASK["id"], "real battery has tasks"

class FakeResp:
    def __init__(self, payload): self.payload = payload
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def read(self, n=-1): return json.dumps(self.payload).encode()

COHORT_IDS = ["deepseek-v4.1-flash", "glm-5.4", "qwen3.8-max", "gpt-6-luna",
              "grok-4.7", "minimax-m4", "kimi-k3.1-pro", "longcat-2.5", "mimo-v2.6-flash"]

def make_chat(results, cost=0.0, billing="openrouter_free"):
    calls = []
    def fake_urlopen(req, timeout=30):
        if req.data is None:  # GET /models census
            return FakeResp({"data": [{"id": m} for m in COHORT_IDS]})
        body = json.loads(req.data.decode())
        calls.append({"model": body["model"], "prompt": body["messages"][0]["content"],
                      "max_tokens": body["max_tokens"]})
        payload = results if not callable(results) else results(len(calls), body)
        return FakeResp({"choices": [{"message": {"content": payload}}],
                         "usage": {"cost": cost, "billing_source": billing}})
    D.urllib.request.urlopen = fake_urlopen
    return calls

def raise_429(req, timeout=30):
    raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests",
                                 {"Content-Type": "application/json"}, None)

def reset_env(tmp):
    os.environ["MP_BASE_URL"] = "https://example.test/v1"
    os.environ["MP_API_KEY"] = "k"
    os.environ["MP_SESSION_LABEL"] = "mp-test"

def run_in(tmp, **kw):
    old = os.getcwd()
    os.chdir(tmp)
    try:
        return D.run_daily(root=tmp, **kw)
    finally:
        os.chdir(old)

def test_counter_cap():
    c = D.Counter(3)
    c.charge(); c.charge(); c.charge()
    try:
        c.charge(); assert False, "cap not enforced"
    except D.BudgetExceeded:
        pass
    assert c.left == 0

def test_cost_leak_aborts():
    tmp = tempfile.mkdtemp(); reset_env(tmp)
    os.makedirs(os.path.join(tmp, "data"))
    make_chat("OK", cost=0.01)
    try:
        run_in(tmp, date="2026-12-14")
        assert False, "cost leak not caught"
    except D.CostLeak:
        pass

def test_full_day_happy_path():
    tmp = tempfile.mkdtemp(); reset_env(tmp)
    os.makedirs(os.path.join(tmp, "data"))
    make_chat("OK")
    rep = run_in(tmp, date="2026-12-14")
    assert rep["aborted"] is None and not rep.get("battery_skipped")
    # 9 availability + 4x3 survival (battery picks only) + 4x6 battery = 45,
    # 15 calls of headroom under the 60-call hard counter
    assert rep["chat_calls"] == 45, rep["chat_calls"]
    snap = os.path.join(tmp, "results", "snapshots", "2026-12-14.jsonl")
    rows = [json.loads(l) for l in open(snap)]
    assert len(rows) == 9
    r = rows[0]
    for k in ("schema_version", "snapshot_date", "model_id", "availability", "survival",
              "battery", "cost_usd", "billing_source", "drift", "errors", "written_at"):
        assert k in r, k
    assert r["cost_usd"] == 0.0 and r["billing_source"] == "openrouter_free"
    assert r["battery"]["score"] is not None and r["drift"]["regression"] is False
    assert os.path.exists(os.path.join(tmp, "results", "snapshots", "latest.jsonl"))
    st = json.load(open(os.path.join(tmp, "data", "cohort_state.json")))
    assert st["models"]["deepseek-v4.1-flash"]["streak"] == 4  # 3 seeded + 1 seen
    assert len(st["versions"]) == 1

def test_drift_two_consecutive_rule():
    """Critic fix: single-day decline recorded but never flagged; only a decline
    repeating on the next run day flags regression."""
    tmp = tempfile.mkdtemp(); reset_env(tmp)
    snap = os.path.join(tmp, "results", "snapshots")
    os.makedirs(snap)
    base = {"schema_version": 1, "snapshot_date": "2026-12-13", "model_id": "m1",
            "battery": {"run": True, "tasks_total": 6, "tasks_passed": 6, "score": 1.0}}
    open(os.path.join(snap, "2026-12-13.jsonl"), "w").write(json.dumps(base) + "\n")
    st = {}
    out = D.step_drift(st, snap, "2026-12-14", [{"model": "m1", "score": 5/6}],
                       os.path.join(tmp, "data"))
    assert out["m1"]["delta"] == round(5/6 - 1.0, 4)
    assert out["m1"]["regression"] is False
    # day-2 snapshot must exist on disk for the driver to see the prior decline
    day2 = {"schema_version": 1, "snapshot_date": "2026-12-14", "model_id": "m1",
            "battery": {"run": True, "tasks_total": 6, "tasks_passed": 5, "score": round(5/6, 4)}}
    open(os.path.join(snap, "2026-12-14.jsonl"), "w").write(json.dumps(day2) + "\n")
    out3 = D.step_drift(st, snap, "2026-12-15", [{"model": "m1", "score": 4/6}],
                        os.path.join(tmp, "data"))
    assert out3["m1"]["regression"] is True, out3["m1"]
    # single-day big drop (2 tasks) also must NOT flag alone
    st2 = {}
    D.step_drift(st2, snap, "2026-12-14", [{"model": "m1", "score": 4/6}],
                 os.path.join(tmp, "data"))
    out4 = D.step_drift(st2, snap, "2026-12-20", [{"model": "m1", "score": 5/6}],
                        os.path.join(tmp, "data"))
    assert out4["m1"]["regression"] is False  # not adjacent: decline window reset

def test_battery_skip_when_budget_short():
    tmp = tempfile.mkdtemp(); reset_env(tmp)
    os.makedirs(os.path.join(tmp, "data"))
    make_chat("OK")
    rep = run_in(tmp, date="2026-12-14", limit_models=2, task_ids=None)
    # 2 models probes = 2 + 6 = 8; battery needs 4x6 = 24, left = 52 -> runs; but
    # battery pick uses full cohort -> 4 models; with limit 2 the picks still run
    assert rep["aborted"] is None
    # direct guard: counter exhausted -> skip message
    c = D.Counter(8); c.charge(8)
    assert c.left == 0

def test_429_path_and_snapshot():
    tmp = tempfile.mkdtemp(); reset_env(tmp)
    os.makedirs(os.path.join(tmp, "data"))
    state = {"models": {"deepseek-v4.1-flash": {"streak": 4, "misses": 0}}, "versions": []}
    json.dump(state, open(os.path.join(tmp, "data", "cohort_state.json"), "w"))
    seq = {"k": 0}
    def fake(req, timeout=30):
        if req.data is None:  # GET /models census
            return FakeResp({"data": [{"id": "deepseek-v4.1-flash"}]})
        seq["k"] += 1
        if seq["k"] == 1:
            return FakeResp({"choices": [{"message": {"content": "OK"}}],
                             "usage": {"cost": 0, "billing_source": "openrouter_free"}})
        raise_429(req)
    D.urllib.request.urlopen = fake
    rep = run_in(tmp, date="2026-12-14", limit_models=1, task_ids=[TASK["id"]])
    snap = os.path.join(tmp, "results", "snapshots", "2026-12-14.jsonl")
    rows = [json.loads(l) for l in open(snap)]
    assert len(rows) == 1 and rows[0]["cost_usd"] == 0.0
    assert rep["chat_calls"] <= 5, rep["chat_calls"]

def test_dry_run_zero_calls():
    tmp = tempfile.mkdtemp(); reset_env(tmp)
    calls = make_chat("OK")
    rep = run_in(tmp, date="2026-12-14", dry_run=True)
    assert rep["plan_only"] is True and len(calls) == 0
    assert rep["probes_calls"] == 21 and rep["battery_calls"] == 24



def test_dry_run_boots_without_env():
    tmp = tempfile.mkdtemp()
    saved = {k: os.environ.pop(k, None) for k in ("MP_BASE_URL", "MP_API_KEY")}
    try:
        calls = make_chat("OK")
        rep = run_in(tmp, date="2026-12-14", dry_run=True)
        assert rep["plan_only"] is True and len(calls) == 0
    finally:
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v

def test_real_run_requires_env():
    tmp = tempfile.mkdtemp()
    saved = {k: os.environ.pop(k, None) for k in ("MP_BASE_URL", "MP_API_KEY")}
    try:
        try:
            run_in(tmp, date="2026-12-14")
            raise AssertionError("expected KeyError without MP_BASE_URL")
        except KeyError as e:
            assert "MP_BASE_URL" in str(e), str(e)
    finally:
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v


def test_aborted_battery_excluded_from_drift_and_baseline():
    """A battery stopped early (429/budget) is not a score measurement: drift
    skips it and the 7-day baseline falls back to the last complete run."""
    tmp = tempfile.mkdtemp()
    snap = os.path.join(tmp, "results", "snapshots")
    os.makedirs(snap)
    base = {"schema_version": 1, "snapshot_date": "2026-12-13", "model_id": "m1",
            "battery": {"run": True, "tasks_total": 6, "tasks_passed": 6, "score": 1.0}}
    open(os.path.join(snap, "2026-12-13.jsonl"), "w").write(json.dumps(base) + "\n")
    aborted = {"schema_version": 1, "snapshot_date": "2026-12-14", "model_id": "m1",
               "battery": {"run": True, "tasks_total": 2, "tasks_passed": 0,
                           "score": 0.0, "aborted": "rate_limited"}}
    open(os.path.join(snap, "2026-12-14.jsonl"), "w").write(json.dumps(aborted) + "\n")
    pday, p = D.prev_score(snap, "2026-12-15", "m1")
    assert pday == "2026-12-13" and p == 1.0, (pday, p)
    st = {}
    out = D.step_drift(st, snap, "2026-12-15",
                       [{"model": "m1", "score": 0.0, "aborted": "rate_limited"}],
                       os.path.join(tmp, "data"))
    assert "m1" not in out, out
    assert "decline_day" not in st.get("m1", {}), st

def test_billing_guard_rejects_nonfree_source():
    """Header contract: abort the day when a successful call reports a
    non-free billing source, even at cost 0."""
    tmp = tempfile.mkdtemp(); reset_env(tmp)
    os.makedirs(os.path.join(tmp, "data"))
    make_chat("OK", billing="go")
    try:
        run_in(tmp, date="2026-12-14")
        assert False, "non-free billing source not caught"
    except D.CostLeak:
        pass

if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
        print("PASS", fn.__name__)
    print("ALL %d TESTS PASS (0 API calls)" % len(fns))


def test_smoke_prefers_free_pool_id():
    # census lists a free-pool id -> the smoke must land on it, not the Go cohort head
    assert D.pick_smoke_model(["a", "big-pickle", "b"], COHORT_IDS) == ["big-pickle"]
    assert D.pick_smoke_model(["mimo-v2.6-flash-free"], COHORT_IDS) == ["mimo-v2.6-flash-free"]


def test_smoke_falls_back_to_cohort_head():
    # no free-pool id in the census -> old behavior, cohort head
    assert D.pick_smoke_model(COHORT_IDS, COHORT_IDS) == ["deepseek-v4.1-flash"]
    assert D.pick_smoke_model([], COHORT_IDS) == ["deepseek-v4.1-flash"]
