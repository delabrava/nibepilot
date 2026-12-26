"""v1.9.57 (Del E): 2-week VV-AI shower chart, picked from upstream 6dfa3f4.

Only the shower-chart part of upstream's test_fix_1957_history_curve_ui.py.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "nibepilot"))

from backend.engine.vv_ai import VvAiEngine, iso_week_info  # noqa: E402

TZ = "Europe/Stockholm"


class TestDelEVvAiTwoWeeks(unittest.TestCase):
    def test_one_week_omits_other_week_and_keeps_weekly_chart(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            eng = VvAiEngine(data_dir=d, seed_demo=False)
            ts = datetime(2026, 12, 23, 15, 0, tzinfo=ZoneInfo(TZ)).timestamp()
            hw_cfg = {
                "enabled": True,
                "vv_ai_cycle_weeks": 1,
                "vv_ai_learning_enabled": True,
                "vv_ai_use_price": False,
            }
            res = eng.build_plan_and_evaluate(hw_cfg, {"hotwater_charging": 50.0, "priority_mode": "heating"}, [], ts)
            self.assertNotIn("other_week", res)
            self.assertEqual(len(res["weekly_chart"]), 168)
            self.assertEqual(len(res["observed_168"]), 168)

    def test_two_weeks_returns_other_week_and_handles_53_week_year_boundary(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            eng = VvAiEngine(data_dir=d, seed_demo=False)
            eng.store["profile_even"][10] = 4.5
            eng.store["observed_even"][10] = True
            eng.store["profile_odd"][20] = 6.0
            eng.store["observed_odd"][20] = True

            # Normal week (2026-12-23 = W52 even; prev week = W51 odd -> is_prev_week True)
            ts_w52 = datetime(2026, 12, 23, 15, 0, tzinfo=ZoneInfo(TZ)).timestamp()
            hw_cfg = {
                "enabled": True,
                "vv_ai_cycle_weeks": 2,
                "vv_ai_learning_enabled": True,
                "vv_ai_use_price": False,
            }
            res52 = eng.build_plan_and_evaluate(hw_cfg, {"hotwater_charging": 50.0, "priority_mode": "heating"}, [], ts_w52)
            self.assertEqual(res52["active_week_parity"], "even")
            self.assertIn("other_week", res52)
            ow52 = res52["other_week"]
            self.assertEqual(ow52["parity"], "odd")
            self.assertTrue(ow52["is_prev_week"])
            self.assertEqual(ow52["iso_week"], 51)
            self.assertEqual(ow52["profile_drop_c"][20], 6.0)
            self.assertTrue(ow52["observed"][20])

            # Year boundary (2027-01-06 = W1 odd; prev week = W53 odd -> same parity!
            # So even weeks fallback to W52 with is_prev_week=False)
            ts_w1 = datetime(2027, 1, 6, 15, 0, tzinfo=ZoneInfo(TZ)).timestamp()
            self.assertEqual(iso_week_info(ts_w1, TZ), (1, "odd"))
            res1 = eng.build_plan_and_evaluate(hw_cfg, {"hotwater_charging": 50.0, "priority_mode": "heating"}, [], ts_w1)
            self.assertEqual(res1["active_week_parity"], "odd")
            ow1 = res1["other_week"]
            self.assertEqual(ow1["parity"], "even")
            self.assertFalse(ow1["is_prev_week"])
            self.assertEqual(ow1["iso_week"], 52)
            self.assertEqual(ow1["profile_drop_c"][10], 4.5)
            self.assertTrue(ow1["observed"][10])


if __name__ == "__main__":
    unittest.main()
