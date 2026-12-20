"""fork 1.9.40.3: switch that lets the hunting guard notify and log without
freezing the curve offset (safety.hunting_freeze_enabled)."""

from __future__ import annotations

import asyncio
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, List

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "nibepilot"))

from backend.config_store import DEFAULT_CONFIG, ConfigStore  # noqa: E402
from backend.engine.write_governor import OffsetGovernor, resolve_rules  # noqa: E402
from backend.main import NibePilotApp  # noqa: E402

DAY0 = 1_765_666_800.0  # 2026-12-14 00:00 Stockholm
SIG = {"price": 0.0, "weather": 0.0, "indoor": 0.0, "away": 0.0, "peak": 0.0, "solar": False, "base": 1.0}


def _rules(freeze: Any = None) -> dict:
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    cfg["pump_profile"].update({"model_id": "f750", "pump_type": "exhaust", "pump_series": "f_series"})
    if freeze is not None:
        cfg["safety"]["hunting_freeze_enabled"] = freeze
    return resolve_rules(cfg)


def _flip(g: OffsetGovernor, rules: dict, n: int, start: float = DAY0, cur: float = 2.0):
    """Indoor-only flips every 80 min (past the 75 min hold), planned inputs unchanged."""
    results = []
    for i in range(n):
        raw = 3.0 if i % 2 == 0 else 2.0
        res = g.decide(1, raw, 1.0, cur, 1.0, start + i * 80 * 60, rules, {**SIG, "indoor": raw - 1.0}, False)
        cur = res["value"]
        results.append(res)
    return results


class TestRules(unittest.TestCase):
    def test_default_is_freeze_on(self) -> None:
        self.assertTrue(DEFAULT_CONFIG["safety"]["hunting_freeze_enabled"])
        self.assertTrue(_rules()["hunting_freeze"])
        self.assertFalse(_rules(False)["hunting_freeze"])

    def test_config_store_keeps_the_switch(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            Path(d, "config.json").write_text(json.dumps({"safety": {"hunting_freeze_enabled": False}}), encoding="utf-8")
            self.assertIs(ConfigStore(d).get()["safety"]["hunting_freeze_enabled"], False)


class TestGovernorSwitch(unittest.TestCase):
    def test_freeze_on_still_freezes(self) -> None:
        g = OffsetGovernor()
        res = _flip(g, _rules(), 6)
        self.assertTrue(any(r["status"] == "hunting" for r in res))
        self.assertEqual(g.systems["s1"]["frozen_value"], 1.0)
        ev = g.pop_events()
        self.assertEqual(len(ev), 1)
        self.assertNotIn("frozen", ev[0])

    def test_freeze_off_keeps_steering_and_notifies_once_per_window(self) -> None:
        g = OffsetGovernor()
        rules = _rules(False)
        res = _flip(g, rules, 6)
        self.assertFalse(any(r["status"] in ("hunting", "frozen") for r in res))
        self.assertEqual([r["value"] for r in res], [3.0, 2.0, 3.0, 2.0, 3.0, 2.0], "follows every wanted change")
        self.assertFalse(g.systems["s1"].get("frozen_until"))
        ev = g.pop_events()
        self.assertEqual(len(ev), 1)
        self.assertIs(ev[0]["frozen"], False)
        self.assertEqual(ev[0]["window_h"], 6.0)
        self.assertIn("bara notis", res[-1]["reason_sv"])

        # More flips inside the same 6 h window: no new notice.
        more = _flip(g, rules, 3, start=DAY0 + 6 * 80 * 60, cur=2.0)
        self.assertFalse(any(r.get("trip") for r in more))
        self.assertEqual(g.pop_events(), [])

    def test_freeze_off_notifies_again_after_the_window(self) -> None:
        g = OffsetGovernor()
        rules = _rules(False)
        _flip(g, rules, 6)
        self.assertEqual(len(g.pop_events()), 1)
        later = DAY0 + 6 * 80 * 60 + 6 * 3600
        _flip(g, rules, 6, start=later, cur=2.0)
        self.assertEqual(len(g.pop_events()), 1)

    def test_freeze_off_safety_guard_unchanged(self) -> None:
        g = OffsetGovernor()
        rules = _rules(False)
        _flip(g, rules, 6)
        safe = g.decide(1, -1.0, 1.0, 2.0, 1.0, DAY0 + 6 * 80 * 60, rules, {**SIG, "guard": True}, True)
        self.assertEqual((safe["value"], safe["status"]), (-1.0, "urgent"))


class TestReport(unittest.TestCase):
    def test_notice_only_trip_logged_and_notified(self) -> None:
        async def _run() -> None:
            with tempfile.TemporaryDirectory() as d:
                app = NibePilotApp(data_dir=d)
                notes: List[Any] = []

                async def fake_note(title: str, message: str, nid: str) -> bool:
                    notes.append((title, message, nid))
                    return True

                app.ha.create_notification = fake_note  # type: ignore[method-assign]
                cfg = copy.deepcopy(DEFAULT_CONFIG)
                cfg["operation_mode"] = "active"
                trip = {"system": 1, "value": 3.0, "reversals": 4, "window_h": 6.0,
                        "until_ts": DAY0 + 6 * 3600, "frozen": False}
                await app._report_governor_trips(cfg, {"governor": {"trips": [trip]}})
                self.assertEqual(len(notes), 1)
                self.assertEqual(notes[0][2], "nibepilot_hunting_guard")
                self.assertIn("bara notis", notes[0][1])
                self.assertIn("fortsätter styra", notes[0][1])
                self.assertNotIn("fryser", notes[0][1])
                logs = [r for r in app.history_store.get_logs(10) if "bara notis" in r["msg_sv"]]
                self.assertEqual(len(logs), 1)
                cfg["operation_mode"] = "simulation"
                await app._report_governor_trips(cfg, {"governor": {"trips": [trip]}})
                self.assertEqual(len(notes), 1, "no HA notice in simulation")
                logs = [r for r in app.history_store.get_logs(10) if "bara notis" in r["msg_sv"]]
                self.assertEqual(len(logs), 2, "still logged in simulation")

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
