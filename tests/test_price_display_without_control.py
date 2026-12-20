"""Fork 1.9.37.5: the price is shown (and recorded for the cost) also when
price control is off, without changing the control."""

from __future__ import annotations

import copy
import re
import sys
import unittest
from pathlib import Path

PROJECT_APP_DIR = Path(__file__).resolve().parent.parent / "nibepilot"
sys.path.insert(0, str(PROJECT_APP_DIR))

from backend.config_store import DEFAULT_CONFIG  # noqa: E402
from backend.engine.controller import ControlEngine  # noqa: E402

NOW = 1_760_000_000.0


def _slots(level: str = "VERY_EXPENSIVE", hw_level: str = "VERY_EXPENSIVE"):
    return [
        {"start_ts": NOW - 1800.0, "end_ts": NOW + 1800.0,
         "adj_price": 4.0, "heat_level": level, "hw_level": hw_level},
        {"start_ts": NOW + 1800.0, "end_ts": NOW + 5400.0,
         "adj_price": 1.0, "heat_level": "NORMAL", "hw_level": "NORMAL"},
    ]


def _cfg(enabled: bool):
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    cfg["price"]["enabled"] = enabled
    return cfg


class TestPriceDisplayWithoutControl(unittest.TestCase):
    def setUp(self):
        self.eng = ControlEngine(seed_demo=False)

    def test_prices_shown_when_control_off(self):
        res = self.eng._eval_price(_cfg(False), {"outdoor_temp": 0.0}, _slots(), NOW)
        self.assertFalse(res["enabled"])
        self.assertAlmostEqual(res["current_price"], 4.0)
        self.assertAlmostEqual(res["avg_price"], 2.5)
        self.assertAlmostEqual(res["min_price"], 1.0)
        self.assertAlmostEqual(res["max_price"], 4.0)
        self.assertAlmostEqual(res["spread"], 3.0)

    def test_control_stays_neutral_when_off(self):
        res = self.eng._eval_price(_cfg(False), {"outdoor_temp": 0.0}, _slots(), NOW)
        self.assertEqual(res["offset"], 0.0)
        self.assertEqual(res["heat_level"], "NORMAL")
        self.assertEqual(res["hw_level"], "NORMAL")
        self.assertEqual(res["level"], "normal")
        self.assertIsNone(res["dm_override"])
        self.assertFalse(res["is_cheapest_hw_slot"])
        self.assertFalse(res["is_peak_slot"])
        self.assertEqual(res["reason_sv"], "")
        # With control on, the same slot does cut the curve.
        on = self.eng._eval_price(_cfg(True), {"outdoor_temp": 0.0}, _slots(), NOW)
        self.assertLess(on["offset"], 0.0)

    def test_no_slots_or_expired_still_no_price(self):
        res = self.eng._eval_price(_cfg(False), {}, [], NOW)
        self.assertIsNone(res["current_price"])
        expired = self.eng._eval_price(_cfg(False), {}, _slots(), NOW + 3 * 86400.0)
        self.assertIsNone(expired["current_price"])
        self.assertFalse(expired["enabled"])
        self.assertEqual(expired["offset"], 0.0)

    def test_curve_offset_unchanged_by_prices_when_off(self):
        cfg = _cfg(False)
        tel = {"outdoor_temp": 0.0, "indoor_temp_s1": 21.0, "hotwater_top": 50.0}
        with_prices = self.eng.evaluate(cfg, tel, [], _slots(), now_ts=NOW)
        without = self.eng.evaluate(cfg, tel, [], [], now_ts=NOW)
        self.assertEqual(
            with_prices["combined"].get("offset_s1"), without["combined"].get("offset_s1")
        )
        self.assertIsNotNone(with_prices["price"]["current_price"])

    def test_vv_ai_fallback_still_uses_slot_level_when_off(self):
        # Before 1.9.37.5 current_price was None with control off, so the
        # VV-AI fallback read the level from the slot. It must still do so,
        # not the neutral hw_level of the display-only result.
        cfg = _cfg(False)
        cfg["hotwater"]["enabled"] = True
        cfg["hotwater"]["strategy"] = "vv_ai"
        cfg["hotwater"]["vv_ai_use_price"] = True
        tel = {"hotwater_top": 50.0, "outdoor_temp": 0.0}
        vv = {"has_learned_plan": False, "want_heat": False}
        slots = _slots(hw_level="VERY_EXPENSIVE")
        shown = self.eng._eval_price(cfg, tel, slots, NOW)
        old_style = dict(shown, current_price=None, avg_price=None, min_price=None, max_price=None)
        a = self.eng._eval_hotwater(cfg, tel, shown, vv, NOW, {}, prepared_slots=slots)
        b = self.eng._eval_hotwater(cfg, tel, old_style, vv, NOW, {}, prepared_slots=slots)
        self.assertEqual(a.get("demand_mode"), b.get("demand_mode"))
        self.assertEqual(a.get("reason_sv"), b.get("reason_sv"))

    def test_overview_tile_hides_level_when_off(self):
        js = (PROJECT_APP_DIR / "frontend" / "app.js").read_text(encoding="utf-8")
        self.assertIn('pr.enabled ? `${pr.heat_level || ""} • ` : ""', js)

    def test_fork_version(self):
        text = (PROJECT_APP_DIR / "config.yaml").read_text(encoding="utf-8")
        # Fork versions are the upstream version plus a 4th digit. Checking
        # one exact number broke at every bump, so check the format only.
        self.assertRegex(text, re.compile(r'^version: "\d+\.\d+\.\d+\.\d+"$', re.M))


if __name__ == "__main__":
    unittest.main()
