"""fork 1.9.40.1: warm house (fireplace, sun) lowers the curve fast.

Upstream 1.9.39 averages the indoor sensor over 60 min and holds new targets
for 75 min on exhaust-air pumps (cautious pace). A clear overshoot measured on
the 15 min average now uses that average and skips the hold time when the
curve is lowered."""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "nibepilot"))

from backend.config_store import DEFAULT_CONFIG  # noqa: E402
from backend.engine.controller import ControlEngine  # noqa: E402

T0 = 1_765_666_800.0  # 2026-12-14 00:00 Stockholm


def _cfg(warm_fast: bool = True) -> dict:
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    cfg["pump_profile"].update({"model_id": "f750", "pump_type": "exhaust", "pump_series": "f_series"})
    cfg["location"]["time_zone"] = "Europe/Stockholm"
    cfg["price"]["enabled"] = False
    cfg["weather"]["enabled"] = False
    cfg["indoor"].update(
        {"enabled": True, "target_s1": 21.0, "gain_s1": 1.0, "deadband_c": 0.2, "max_indoor_offset": 3.0, "warm_fast_enabled": warm_fast}
    )
    cfg["pump_settings"]["base_offset_s1"] = -2.0
    return cfg


def _run(cfg: dict, fire_min: int):
    """Steady 21.0 °C, then it cools to 19.9 °C until NibePilot raises to -1.
    10 min after that raise (inside the 75 min hold) a fire gives 22.0 °C."""
    eng = ControlEngine(seed_demo=False)
    tel = {"outdoor_temp": -2.0, "degree_minutes": -100.0}
    cur = -2.0
    res = None
    t = T0

    def step(temp: float) -> None:
        nonlocal cur, res, t
        res = eng.evaluate(cfg, {**tel, "indoor_temp_s1": temp, "current_offset_s1": cur}, [], [], now_ts=t)
        cur = res["combined"]["offset_s1"]
        t += 60

    for _ in range(90):
        step(21.0)
    assert cur == -2.0
    for _ in range(120):
        step(19.9)
        if cur != -2.0:
            break
    raised = cur
    for _ in range(10):
        step(20.6)
    for _ in range(fire_min):
        step(22.0)
    return raised, cur, res


class TestWarmFast(unittest.TestCase):
    def test_default_is_on(self) -> None:
        self.assertIs(DEFAULT_CONFIG["indoor"]["warm_fast_enabled"], True)

    def test_inside_dead_band_is_not_warm(self) -> None:
        eng = ControlEngine(seed_demo=False)
        res = eng.evaluate(_cfg(True), {"outdoor_temp": -2.0, "indoor_temp_s1": 21.15, "current_offset_s1": -2.0}, [], [], now_ts=T0)
        self.assertFalse(res["indoor"]["warm_fast_s1"])

    def test_fire_lowers_within_hold_time(self) -> None:
        raised, cur, res = _run(_cfg(True), fire_min=15)
        self.assertEqual(raised, -1.0)
        self.assertLess(cur, -1.0)
        self.assertTrue(res["indoor"]["warm_fast_s1"])
        self.assertIn("Varmt hus", res["indoor"]["reason_sv"])

    def test_off_keeps_upstream_hold(self) -> None:
        raised, cur, res = _run(_cfg(False), fire_min=15)
        self.assertEqual(raised, -1.0)
        self.assertEqual(cur, -1.0)
        self.assertFalse(res["indoor"]["warm_fast_s1"])

    def test_overshoot_below_step_threshold_keeps_offset(self) -> None:
        # 21.4 °C is 0.4 above target: with gain 1.0 the step needs > 0.55.
        cfg = _cfg(True)
        eng = ControlEngine(seed_demo=False)
        tel = {"outdoor_temp": -2.0, "degree_minutes": -100.0}
        res = None
        for i in range(30):
            res = eng.evaluate(cfg, {**tel, "indoor_temp_s1": 21.4, "current_offset_s1": -2.0}, [], [], now_ts=T0 + i * 60)
        self.assertEqual(res["combined"]["offset_s1"], -2.0)


if __name__ == "__main__":
    unittest.main()
