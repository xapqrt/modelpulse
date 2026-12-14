import unittest

import hashlib
import json

import os as _os, sys as _sys
_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
from modelpulse.battery import BATTERY_VERSION, battery_hash, check, TASKS, BY_ID


class TestCheckers(unittest.TestCase):
    def test_exact_case_insensitive(self):
        t = BY_ID["instr-banana"]
        self.assertTrue(check(t, "BANANA"))
        self.assertTrue(check(t, "banana"))
        self.assertFalse(check(t, "BANANA."))

    def test_contains(self):
        t = BY_ID["know-capital-australia"]
        self.assertTrue(check(t, "The capital is Canberra."))
        self.assertFalse(check(t, "Sydney"))

    def test_numeric_extracts_first_number(self):
        t = BY_ID["arith-17x23"]
        self.assertTrue(check(t, "391"))
        self.assertTrue(check(t, "The answer is 391."))
        self.assertFalse(check(t, "392"))
        self.assertFalse(check(t, "no idea"))

    def test_strawberry_counts_letters(self):
        self.assertTrue(check(BY_ID["str-strawberry"], "3"))
        self.assertFalse(check(BY_ID["str-strawberry"], "2"))

    def test_battery_is_frozen_shape(self):
        self.assertEqual(len(TASKS), 6)
        self.assertEqual(len({t["id"] for t in TASKS}), 6)
        for t in TASKS:
            self.assertIn(t["checker"], {"exact", "contains", "numeric"})
            self.assertTrue(t["expected"].strip())


    def test_battery_hash_is_deterministic(self):
        self.assertEqual(battery_hash(), "2343cc108e7d5dd8")  # hard-coded snapshot: editing TASKS without bumping BATTERY_VERSION fails here
        self.assertEqual(battery_hash(), battery_hash())
        self.assertEqual(BATTERY_VERSION, 1)


if __name__ == "__main__":
    unittest.main()
