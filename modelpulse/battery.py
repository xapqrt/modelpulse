"""Fixed battery: deterministic tasks with machine-checkable answers.

The battery is frozen on creation. Changing a prompt, an expected answer, or a
checker invalidates the longitudinal series; add new tasks with a new id instead.
Every checker is exact/contains/numeric on the model's text output. No LLM judge.
"""

import hashlib
import json

TASKS = [
    {"id": "arith-17x23", "prompt": "What is 17 * 23? Answer with just the number.", "checker": "numeric", "expected": "391"},
    {"id": "arith-97mod12", "prompt": "What is 97 mod 12? Answer with just the number.", "checker": "numeric", "expected": "1"},
    {"id": "str-strawberry", "prompt": "How many r's are in the word strawberry? Answer with just the number.", "checker": "numeric", "expected": "3"},
    {"id": "instr-banana", "prompt": "Reply with exactly the word BANANA and nothing else.", "checker": "exact", "expected": "BANANA"},
    {"id": "code-2**10", "prompt": "What does print(2**10) output? Answer with just the number.", "checker": "numeric", "expected": "1024"},
    {"id": "know-capital-australia", "prompt": "What is the capital of Australia? Answer with just the city name.", "checker": "contains", "expected": "Canberra"},
]

BATTERY_VERSION = 1


def battery_hash() -> str:
    """sha256 over the canonical task list; recorded with every run so a silent
    battery edit can never be read as drift. Bump BATTERY_VERSION when the
    battery changes."""
    return hashlib.sha256(json.dumps(TASKS, sort_keys=True).encode()).hexdigest()[:16]


BY_ID = {t["id"]: t for t in TASKS}


def _normalize(text: str) -> str:
    return " ".join(text.strip().casefold().split())


def check(task: dict, output: str) -> bool:
    """Score one output against one task. Deterministic, no model in the loop."""
    got = _normalize(output or "")
    if task["checker"] == "exact":
        return got == _normalize(task["expected"])
    if task["checker"] == "contains":
        return _normalize(task["expected"]) in got
    if task["checker"] == "numeric":
        digits = ""
        for ch in got:
            if ch.isdigit() or (ch == "-" and digits == ""):
                digits += ch
            elif digits:
                break
        try:
            return digits and float(digits) == float(task["expected"])
        except ValueError:
            return False
    raise ValueError(f"unknown checker {task['checker']!r}")
