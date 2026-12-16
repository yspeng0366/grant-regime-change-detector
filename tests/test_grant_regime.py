import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.grant_regime import PeriodSnapshot, detect


def snap(period, expected=100.0, received=100.0, flag=True, balance=None):
    # All amounts are illustrative example values.
    return PeriodSnapshot(period, expected, received, flag, balance)


def good_history(n=4):
    return [snap(f"2026-{i:02d}") for i in range(1, n + 1)]


class TestDetect(unittest.TestCase):
    def test_normal_history_only(self):
        self.assertEqual(detect(good_history())["verdict"], "normal")

    def test_already_claimed(self):
        r = detect(good_history(), snap("2026-05"))
        self.assertEqual(r["verdict"], "already_claimed_this_period")

    def test_already_claimed_via_balance_only(self):
        cur = snap("2026-05", received=0.0, balance=100.0)
        self.assertEqual(detect(good_history(), cur)["verdict"],
                         "already_claimed_this_period")

    def test_missed_claim(self):
        cur = snap("2026-05", received=0.0, flag=False)
        self.assertEqual(detect(good_history(), cur)["verdict"], "missed_claim")

    def test_missed_claim_needs_expected(self):
        cur = snap("2026-05", expected=0.0, received=0.0, flag=False)
        self.assertEqual(detect(good_history(), cur)["verdict"], "normal")

    def test_discontinued_streak(self):
        hist = good_history(2) + [snap(f"2026-{i:02d}", received=0.0)
                                  for i in (3, 4, 5)]
        r = detect(hist)
        self.assertEqual(r["verdict"], "regime_discontinued_suspected")
        self.assertEqual(r["evidence"]["streak"], 3)

    def test_discontinued_including_current(self):
        hist = good_history(2) + [snap("2026-03", received=0.0),
                                  snap("2026-04", received=0.0)]
        r = detect(hist, snap("2026-05", received=0.0))
        self.assertEqual(r["verdict"], "regime_discontinued_suspected")

    def test_single_flag_without_receipt_not_discontinued(self):
        hist = good_history(3) + [snap("2026-04", received=0.0)]
        r = detect(hist)
        self.assertEqual(r["verdict"], "normal")
        self.assertTrue(any("watch" in x for x in r["reasons"]))

    def test_two_flag_without_receipt_not_discontinued(self):
        hist = good_history(2) + [snap("2026-03", received=0.0),
                                  snap("2026-04", received=0.0)]
        self.assertEqual(detect(hist)["verdict"], "normal")

    def test_streak_broken_by_receipt(self):
        hist = [snap("a", received=0.0), snap("b", received=0.0),
                snap("c"), snap("d", received=0.0), snap("e", received=0.0)]
        self.assertEqual(detect(hist)["verdict"], "normal")

    def test_streak_broken_by_flag_false(self):
        hist = good_history(1) + [snap("b", received=0.0),
                                  snap("c", received=0.0, flag=False),
                                  snap("d", received=0.0),
                                  snap("e", received=0.0)]
        self.assertEqual(detect(hist)["verdict"], "normal")

    def test_amount_changed_current(self):
        r = detect(good_history(), snap("2026-05", received=50.0))
        self.assertEqual(r["verdict"], "amount_changed")
        self.assertAlmostEqual(r["evidence"]["deviation_ratio"], 0.5)

    def test_amount_within_tolerance_is_claimed(self):
        r = detect(good_history(), snap("2026-05", received=104.0))
        self.assertEqual(r["verdict"], "already_claimed_this_period")

    def test_amount_changed_history_only(self):
        hist = good_history(4) + [snap("2026-05", received=200.0)]
        self.assertEqual(detect(hist)["verdict"], "amount_changed")

    def test_amount_change_needs_baseline(self):
        r = detect(good_history(2), snap("2026-03", received=50.0))
        self.assertEqual(r["verdict"], "already_claimed_this_period")

    def test_insufficient_history_empty(self):
        self.assertEqual(detect([])["verdict"], "insufficient_history")

    def test_insufficient_history_short(self):
        self.assertEqual(detect(good_history(2))["verdict"],
                         "insufficient_history")

    def test_discontinued_outranks_insufficient(self):
        hist = [snap(c, received=0.0) for c in "abc"]
        self.assertEqual(detect(hist, min_history=5)["verdict"],
                         "regime_discontinued_suspected")

    def test_custom_streak(self):
        hist = good_history(3) + [snap("d", received=0.0),
                                  snap("e", received=0.0)]
        self.assertEqual(detect(hist, discontinued_streak=2)["verdict"],
                         "regime_discontinued_suspected")

    def test_negative_balance_change_allowed(self):
        cur = snap("2026-05", received=100.0, balance=-30.0)
        self.assertEqual(detect(good_history(), cur)["verdict"],
                         "already_claimed_this_period")

    def test_negative_amount_rejected(self):
        with self.assertRaises(ValueError):
            detect([snap("a", expected=-1.0)])

    def test_nan_rejected(self):
        with self.assertRaises(ValueError):
            detect([snap("a", received=math.nan)])

    def test_inf_rejected(self):
        with self.assertRaises(ValueError):
            detect([], snap("a", balance=math.inf))

    def test_bool_amount_rejected(self):
        with self.assertRaises(TypeError):
            detect([snap("a", expected=True)])

    def test_flag_must_be_bool(self):
        with self.assertRaises(TypeError):
            detect([snap("a", flag=1)])

    def test_history_must_be_list(self):
        with self.assertRaises(TypeError):
            detect(tuple(good_history()))

    def test_snapshot_type_checked(self):
        with self.assertRaises(TypeError):
            detect([{"period": "a"}])

    def test_bool_min_history_rejected(self):
        with self.assertRaises(TypeError):
            detect(good_history(), min_history=True)

    def test_bad_tolerance_rejected(self):
        with self.assertRaises(ValueError):
            detect(good_history(), amount_tolerance_ratio=-0.1)
        with self.assertRaises(ValueError):
            detect(good_history(), amount_tolerance_ratio=math.nan)

    def test_empty_period_rejected(self):
        with self.assertRaises(ValueError):
            detect([snap("")])

    def test_receipt_with_empty_baseline_no_median_error(self):
        # Regression: amount check must not call median on empty baseline.
        self.assertEqual(detect([snap("a")])["verdict"],
                         "insufficient_history")
        self.assertEqual(detect([], snap("a"))["verdict"],
                         "already_claimed_this_period")

    def test_result_shape(self):
        r = detect(good_history())
        self.assertEqual(set(r), {"verdict", "reasons", "evidence"})
        self.assertIsInstance(r["reasons"], list)


if __name__ == "__main__":
    unittest.main()
