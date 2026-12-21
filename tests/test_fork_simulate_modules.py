"""fork 1.9.41.6: Väder and Elpris can run in simulation only.

A simulated module is computed with the user's settings and shown (sim_*
keys in the evaluation), but the pump is controlled exactly as if the module
were off: same curve offset, same degree-minute override, same hot water."""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "nibepilot"))

from backend.config_store import DEFAULT_CONFIG, enforce_parent_child_toggles  # noqa: E402
from backend.engine.controller import ControlEngine  # noqa: E402
from backend.engine.ctl_common import control_config, module_controls, simulated_modules  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
# 2026-12-19 00:00 Stockholm
DAY19 = 1797634800.0
PRICES = [
    0.90, 0.95, 0.90, 0.87, 0.91, 0.89, 0.87, 0.94, 1.01, 1.15, 1.19, 1.19,
    1.30, 1.37, 1.46, 1.56, 1.70, 1.74, 1.70, 1.66, 1.63, 1.62, 1.62, 1.50,
    1.77, 1.75, 1.79, 1.76, 1.73, 1.76, 1.85, 1.91, 1.94, 1.97, 1.99, 2.02,
    2.05, 2.10, 2.22, 2.31, 2.38, 2.39, 2.35, 2.32, 2.21, 2.16, 2.09, 1.98,
]
TEL = {"outdoor_temp": 0.0, "indoor_temp_s1": 21.0, "degree_minutes": -100.0, "current_offset_s1": 0.0, "hotwater_top": 48.0}


def _slots():
    return [
        {"start_ts": DAY19 + h * 3600, "end_ts": DAY19 + (h + 1) * 3600, "price": p}
        for h, p in enumerate(PRICES)
    ]


def _cold_front(now: float):
    # 0 °C now, -8 °C in a few hours: the weather part raises the curve.
    return [{"ts": now + h * 3600, "temp": 0.0 - 1.5 * h, "wind_ms": 2.0, "solar_wm2": 0.0} for h in range(24)]


def _cfg(weather: str = "off", price: str = "off") -> dict:
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    cfg["pump_profile"].update({"model_id": "f1245", "pump_type": "ground", "pump_series": "f_series"})
    cfg["location"]["time_zone"] = "Europe/Stockholm"
    cfg["indoor"]["enabled"] = False
    for name, mode in (("weather", weather), ("price", price)):
        cfg[name]["enabled"] = mode != "off"
        cfg[name]["simulate"] = mode == "sim"
    return cfg


def _real(schedule):
    """The schedule without the simulated keys (what really controls)."""
    return [{k: v for k, v in e.items() if not k.startswith("sim_")} for e in schedule]


def _eval(cfg: dict, now: float, forecast=None, slots=None) -> dict:
    eng = ControlEngine(seed_demo=False)
    return eng.evaluate(cfg, dict(TEL), forecast or [], slots or [], now_ts=now)


class TestConfig(unittest.TestCase):
    def test_defaults_off(self) -> None:
        self.assertIs(DEFAULT_CONFIG["weather"]["simulate"], False)
        self.assertIs(DEFAULT_CONFIG["price"]["simulate"], False)

    def test_turning_module_off_clears_simulate(self) -> None:
        cfg = _cfg("sim", "sim")
        cfg["weather"]["enabled"] = False
        cfg["price"]["enabled"] = False
        enforce_parent_child_toggles(cfg)
        self.assertIs(cfg["weather"]["simulate"], False)
        self.assertIs(cfg["price"]["simulate"], False)

    def test_control_config(self) -> None:
        live = _cfg("on", "on")
        self.assertIs(control_config(live), live)
        self.assertEqual(simulated_modules(live), frozenset())
        sim = _cfg("sim", "on")
        ctrl = control_config(sim)
        self.assertFalse(ctrl["weather"]["enabled"])
        self.assertTrue(ctrl["price"]["enabled"])
        self.assertTrue(sim["weather"]["enabled"], "the user's config is not changed")
        self.assertIs(ctrl["indoor"], sim["indoor"])

    def test_module_controls(self) -> None:
        self.assertTrue(module_controls(_cfg("on"), "weather"))
        self.assertFalse(module_controls(_cfg("sim"), "weather"))
        self.assertFalse(module_controls(_cfg("off"), "weather"))
        self.assertTrue(module_controls(_cfg(price="on"), "price"))
        self.assertFalse(module_controls(_cfg(price="sim"), "price"))


class TestWeatherSimulation(unittest.TestCase):
    def setUp(self) -> None:
        self.now = DAY19 + 12 * 3600
        self.fc = _cold_front(self.now)
        self.live = _eval(_cfg("on"), self.now, self.fc)
        self.off = _eval(_cfg("off"), self.now, self.fc)
        self.sim = _eval(_cfg("sim"), self.now, self.fc)

    def test_live_weather_moves_the_curve(self) -> None:
        self.assertGreater(self.live["weather"]["offset"], 0.5)
        self.assertNotEqual(self.live["combined"]["offset_s1"], self.off["combined"]["offset_s1"])

    def test_simulation_controls_like_off(self) -> None:
        self.assertEqual(self.sim["combined"]["offset_s1"], self.off["combined"]["offset_s1"])
        self.assertEqual(_real(self.sim["schedule"]), self.off["schedule"])

    def test_simulation_shows_live_part(self) -> None:
        w = self.sim["weather"]
        self.assertTrue(w["simulated"])
        self.assertEqual(w["offset"], 0.0)
        self.assertEqual(w["sim_offset"], self.live["weather"]["offset"])
        self.assertEqual(w["forecast_temp"], self.live["weather"]["forecast_temp"])
        self.assertEqual(w["sim_reason_sv"], self.live["weather"]["reason_sv"])
        self.assertEqual(w["reason_sv"], "")

    def test_summary_has_no_simulated_part(self) -> None:
        self.assertEqual(self.sim["summary_sv"], self.off["summary_sv"])

    def test_live_has_no_sim_keys(self) -> None:
        self.assertNotIn("simulated", self.live["weather"])
        self.assertNotIn("sim_weather_offset", self.live["schedule"][0])

    def test_schedule_sim_line_is_the_live_plan(self) -> None:
        sim, live = self.sim["schedule"], self.live["schedule"]
        self.assertEqual(len(sim), len(live))
        self.assertTrue(any(e["weather_offset"] != 0 for e in live))
        for s_e, l_e in zip(sim, live):
            self.assertEqual(s_e["sim_weather_offset"], l_e["weather_offset"])
            self.assertEqual(s_e["sim_planned_offset_s1"], l_e["planned_offset_s1"])
            self.assertEqual(s_e["weather_offset"], 0.0)


class TestPriceSimulation(unittest.TestCase):
    def setUp(self) -> None:
        slots = _slots()
        # first hour where real price control moves the curve
        self.now = None
        for h in range(len(PRICES)):
            now = DAY19 + h * 3600 + 600
            if _eval(_cfg(price="on"), now, slots=slots)["price"]["offset"] != 0.0:
                self.now = now
                break
        self.assertIsNotNone(self.now)
        self.live = _eval(_cfg(price="on"), self.now, slots=slots)
        self.off = _eval(_cfg(price="off"), self.now, slots=slots)
        self.sim = _eval(_cfg(price="sim"), self.now, slots=slots)

    def test_simulation_controls_like_off(self) -> None:
        self.assertEqual(self.sim["combined"]["offset_s1"], self.off["combined"]["offset_s1"])
        self.assertEqual(self.sim["combined"].get("dm_override"), self.off["combined"].get("dm_override"))
        self.assertEqual(self.sim["hotwater"], self.off["hotwater"])
        self.assertEqual(_real(self.sim["schedule"]), self.off["schedule"])

    def test_simulation_shows_live_part(self) -> None:
        p = self.sim["price"]
        self.assertTrue(p["simulated"])
        self.assertFalse(p["enabled"])
        self.assertEqual(p["offset"], 0.0)
        self.assertIsNone(p["dm_override"])
        self.assertEqual(p["sim_offset"], self.live["price"]["offset"])
        self.assertEqual(p["heat_level"], self.live["price"]["heat_level"])
        self.assertEqual(p["current_price"], self.live["price"]["current_price"])

    def test_schedule_sim_line_is_the_live_plan(self) -> None:
        sim, live = self.sim["schedule"], self.live["schedule"]
        self.assertEqual(len(sim), len(live))
        self.assertTrue(any(e["sim_price_offset"] != 0 for e in sim))
        for s_e, l_e in zip(sim, live):
            self.assertEqual(s_e["sim_planned_offset_s1"], l_e["planned_offset_s1"])

    def test_price_levels_hot_water_runs_normal_in_simulation(self) -> None:
        slots = _slots()
        cfgs = {m: _cfg(price=m) for m in ("on", "off", "sim")}
        for cfg in cfgs.values():
            cfg["hotwater"].update({"enabled": True, "strategy": "price_levels"})
        # most expensive hour: real price control blocks or lowers hot water
        now = DAY19 + 41 * 3600 + 600
        res = {m: _eval(cfg, now, slots=slots) for m, cfg in cfgs.items()}
        self.assertNotEqual(res["on"]["hotwater"]["demand_mode"], res["off"]["hotwater"]["demand_mode"])
        self.assertEqual(res["sim"]["hotwater"]["demand_mode"], res["off"]["hotwater"]["demand_mode"])


class TestUi(unittest.TestCase):
    def test_texts_in_both_languages(self) -> None:
        i18n = (ROOT / "nibepilot" / "frontend" / "i18n.js").read_text(encoding="utf-8")
        for key in ("leg_sim_weather:", "leg_sim_plan:", "badge_sim:", "sim_not_written:", "lbl_sim_only:", "desc_sim_weather:", "desc_sim_price:"):
            self.assertEqual(i18n.count(key), 2, key)
        for key in ('"weather.simulate": {', '"price.simulate": {'):
            self.assertEqual(i18n.count(key), 2, key)

    def test_switch_under_master_toggle(self) -> None:
        forms = (ROOT / "nibepilot" / "frontend" / "js" / "forms.js").read_text(encoding="utf-8")
        self.assertIn('simulateBox("weather", c.weather)', forms)
        self.assertIn('simulateBox("price", c.price)', forms)
        app = (ROOT / "nibepilot" / "frontend" / "app.js").read_text(encoding="utf-8")
        self.assertIn('"weather.simulate"]', app)
        self.assertIn('"price.simulate"]', app)
        charts = (ROOT / "nibepilot" / "frontend" / "js" / "charts.js").read_text(encoding="utf-8")
        self.assertIn("s.sim_weather_offset", charts)
        self.assertIn("s.sim_planned_offset_s1", charts)
        html = (ROOT / "nibepilot" / "frontend" / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="weatherLegendSim"', html)
        self.assertIn('id="scheduleLegendSim"', html)


if __name__ == "__main__":
    unittest.main()
