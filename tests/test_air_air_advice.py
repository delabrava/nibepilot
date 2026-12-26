"""Fork 1.9.41.6: advisory setpoint for the air-air heat pump (step 2).

NibePilot suggests the setpoint it would give the air-air heat pump, one
step at a time from the 15 min BT50 average, and logs the suggestion. It
never writes to the unit.
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_APP_DIR = Path(__file__).resolve().parent.parent / "nibepilot"
sys.path.insert(0, str(PROJECT_APP_DIR))

from backend.config_store import DEFAULT_CONFIG  # noqa: E402
from backend.engine.air_air_advisor import AirAirAdvisor, advice_log_texts  # noqa: E402
from backend.ha_telemetry import read_air_air_climate  # noqa: E402
from backend.history_store import HistoryStore  # noqa: E402
from backend.main import NibePilotApp, route_request  # noqa: E402

FRONTEND = PROJECT_APP_DIR / "frontend"
CFG = {"entities": {"air_air_climate": "climate.hall"}, "indoor": {"target_s1": 21.0}, "air_air": dict(DEFAULT_CONFIG["air_air"])}


def _run(adv, temps, start=0, actual=None, quiet=False, heater=0.0, cfg=CFG):
    res, t = None, start
    changes = []
    for temp in temps:
        tel = {"aa_mode": "heat", "indoor_temp_s1": temp, "aa_quiet": quiet, "heater_power": heater}
        if actual is not None:
            tel["aa_setpoint"] = actual
        res = adv.evaluate(tel, cfg, now=t)
        if res["changed"]:
            changes.append((t // 60, res["suggested_setpoint"], res["reason"]))
        t += 60
    return res, changes, t


class TestDefaults(unittest.TestCase):
    def test_defaults(self):
        self.assertEqual(DEFAULT_CONFIG["air_air"], {
            "advice_enabled": True, "band_c": 0.15, "hold_min": 30, "min_setpoint_c": 18.0,
            "max_setpoint_c": 21.0, "start_setpoint_c": 19.0, "quiet_step_c": 1.0, "heater_boost_enabled": True,
        })


class TestRule(unittest.TestCase):
    def test_off_when_unmapped_or_disabled(self):
        a = AirAirAdvisor()
        self.assertFalse(a.evaluate({"aa_mode": "heat"}, {"entities": {}, "air_air": {}})["enabled"])
        cfg = {**CFG, "air_air": {**CFG["air_air"], "advice_enabled": False}}
        self.assertIsNone(a.evaluate({"aa_mode": "heat"}, cfg)["suggested_setpoint"])

    def test_starts_at_start_value_and_waits_hold(self):
        res, changes, _ = _run(AirAirAdvisor(), [20.7] * 29)
        self.assertEqual(res["suggested_setpoint"], 19.0)
        self.assertEqual(res["reason"], "wait")
        self.assertEqual(changes, [])

    def test_steps_up_when_cold_then_down_when_warm(self):
        a = AirAirAdvisor()
        res, changes, t = _run(a, [20.8] * 35)
        self.assertEqual(changes, [(30, 20.0, "cold")])
        res, changes, _ = _run(a, [21.2] * 40, start=t)
        self.assertEqual([c[1:] for c in changes], [(19.0, "warm")])

    def test_inside_band_holds(self):
        res, changes, _ = _run(AirAirAdvisor(), [20.9, 21.1] * 60)
        self.assertEqual(changes, [])
        self.assertEqual(res["suggested_setpoint"], 19.0)

    def test_clamped_to_min_and_max(self):
        a = AirAirAdvisor()
        _, _, t = _run(a, [19.5] * 200)
        self.assertEqual(a.last_suggested, 21.0)
        _run(a, [23.0] * 300, start=t)
        self.assertEqual(a.last_suggested, 18.0)

    def test_entity_limits_and_half_degree_step(self):
        a = AirAirAdvisor()
        t = 0
        for _ in range(35):
            res = a.evaluate({"aa_mode": "heat", "indoor_temp_s1": 20.7, "aa_step": 0.5, "aa_max": 19.5}, CFG, now=t)
            t += 60
        self.assertEqual(res["suggested_setpoint"], 19.5)
        self.assertEqual(res["step"], 0.5)

    def test_quiet_hours_add_a_step(self):
        a = AirAirAdvisor()
        _run(a, [21.0] * 10)
        res, changes, _ = _run(a, [21.0] * 2, start=600, quiet=True)
        self.assertEqual(res["suggested_setpoint"], 20.0)
        self.assertEqual(changes, [(10, 20.0, "quiet")])

    def test_heater_steps_up_at_once(self):
        a = AirAirAdvisor()
        _run(a, [20.95] * 6)
        res, changes, _ = _run(a, [20.95] * 3, start=360, heater=2.0)
        self.assertEqual(changes, [(6, 20.0, "heater")])

    def test_stays_within_one_step_of_actual(self):
        # An HA automation holds the unit at 18 while the house is cold:
        # the advice says 19 (the next move), never winds up to 21.
        a = AirAirAdvisor()
        res, _, _ = _run(a, [20.5] * 300, actual=18.0)
        self.assertEqual(res["suggested_setpoint"], 19.0)

    def test_no_one_cycle_spike_past_the_limit(self):
        # Quiet hours, unit fixed at 19, house cold: the suggestion may
        # reach 20 (one step above the unit) but never flicker to 21.
        a = AirAirAdvisor()
        seen = set()
        t = 0
        for _ in range(400):
            res = a.evaluate({"aa_mode": "heat", "indoor_temp_s1": 20.6, "aa_quiet": True, "aa_setpoint": 19.0}, CFG, now=t)
            seen.add(res["suggested_setpoint"])
            t += 60
        self.assertEqual(max(seen), 20.0)

    def test_hold_restarts_when_someone_else_changes_unit(self):
        a = AirAirAdvisor()
        _, _, t = _run(a, [21.0] * 40, actual=18.0)
        res, changes, _ = _run(a, [20.7] * 20, start=t, actual=20.0)
        self.assertEqual(res["reason"], "wait")
        self.assertEqual(changes, [])

    def test_unavailable_unit_suggests_nothing(self):
        a = AirAirAdvisor()
        res = a.evaluate({"aa_mode": None, "indoor_temp_s1": 21.0}, CFG, now=0)
        self.assertIsNone(res["suggested_setpoint"])

    def test_uses_effective_target_when_given(self):
        # Target 21.5 from HA: 21.0 is now too cold.
        a = AirAirAdvisor()
        t = 0
        for _ in range(35):
            res = a.evaluate({"aa_mode": "heat", "indoor_temp_s1": 21.0}, CFG, now=t, target=21.5)
            t += 60
        self.assertEqual((res["target"], res["suggested_setpoint"]), (21.5, 20.0))

    def test_log_text(self):
        sv, en = advice_log_texts({"previous_setpoint": 19.0, "suggested_setpoint": 20.0, "reason": "cold",
                                   "mean_15min": 20.8, "target": 21.0})
        self.assertEqual(sv, "Förslag luft-luft: börvärde 19 → 20 °C (för kallt, medel 20.80 °C, mål 21.0 °C).")
        self.assertIn("too cold", en)


class TestAttrsAndHistory(unittest.TestCase):
    def test_step_and_limits_from_entity(self):
        out = read_air_air_climate({"state": "heat", "attributes": {"temperature": 19, "target_temp_step": 0.5,
                                                                   "min_temp": 16, "max_temp": 30}})
        self.assertEqual((out["aa_step"], out["aa_min"], out["aa_max"]), (0.5, 16.0, 30.0))

    def test_suggestion_stored_and_exported(self):
        with tempfile.TemporaryDirectory() as tmp:
            hs = HistoryStore(tmp)
            hs.record_sample({"indoor_temp_s1": 21.0, "aa_setpoint": 19.0, "aa_mode": "heat", "aa_suggested": 18.0},
                             {"mode": "active"}, min_interval_sec=0)
            self.assertEqual(hs.get_history(hours=1)[-1]["aa_suggested"], 18.0)
            self.assertIn("aa_suggested", hs.export_telemetry_csv(hours=1).splitlines()[0])

    def test_log_api_lists_and_clears_both_categories(self):
        async def run():
            with tempfile.TemporaryDirectory() as tmp:
                app = NibePilotApp(data_dir=tmp)
                app.history_store.log_decision("active", "air_air", "a", "a")
                app.history_store.log_decision("active", "air_air_advice", "b", "b")
                app.history_store.log_decision("active", "indoor", "c", "c")
                raw = await route_request(app, "GET", "/api/air_air/log", {}, b"")
                logs = json.loads(raw.split(b"\r\n\r\n", 1)[1])["logs"]
                self.assertEqual(sorted(r["msg_sv"] for r in logs), ["a", "b"])
                raw = await route_request(app, "POST", "/api/air_air/log/clear", {}, b"{}")
                self.assertEqual(json.loads(raw.split(b"\r\n\r\n", 1)[1])["removed"], 2)
                left = app.history_store.get_logs(limit=200)
                self.assertIn("c", [r["msg_sv"] for r in left])
                self.assertFalse([r for r in left if r["category"] in ("air_air", "air_air_advice")])
        asyncio.run(run())


class TestFrontend(unittest.TestCase):
    def test_settings_card_legend_and_texts(self):
        html = (FRONTEND / "index.html").read_text(encoding="utf-8")
        forms = (FRONTEND / "js" / "forms.js").read_text(encoding="utf-8")
        view = (FRONTEND / "js" / "air_air_view.js").read_text(encoding="utf-8")
        i18n = (FRONTEND / "i18n.js").read_text(encoding="utf-8")
        self.assertIn('id="formAirAir"', html)
        self.assertIn('data-i18n="leg_air_air_suggested"', html)
        self.assertIn('pts("aa_suggested")', view)
        for path in ("air_air.advice_enabled", "air_air.band_c", "air_air.hold_min", "air_air.quiet_step_c",
                     "air_air.heater_boost_enabled"):
            self.assertIn(f'"{path}"', forms)
        for key in ("card_airair_advice", "sub_airair_advice", "leg_air_air_suggested", "lbl_aa_advice", "lbl_aa_band",
                    "lbl_aa_hold", "lbl_aa_min", "lbl_aa_max", "lbl_aa_start", "lbl_aa_quiet_step", "lbl_aa_heater_boost"):
            self.assertEqual(i18n.count(f"    {key}:"), 2, key)
        self.assertEqual(i18n.count('    "air_air.advice_enabled": {'), 2)


if __name__ == "__main__":
    unittest.main()
