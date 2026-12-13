"""Defrost indicator from 43066 "Defrosting time" (F730/F750 over NibeGW).

The register counts seconds while a defrost runs and is 0 otherwise, so a
defrost is ongoing when it is above 0. These tests cover:

- validation: 43066 with unit s passes the NibeGW profile check; SMO 40's
  43066 ("Activate", 0/1, no unit) and "time to defrosting" do not; the
  S-series profile does not accept 43066,
- discovery: sensor.defrosting_time_43066 is found on NibeGW,
- telemetry: the seconds are read, and tel["defrosting"] follows them
  (above 0 = defrost; 0 = none; unmapped = unknown), also the calm
  "Defrosting in progress" notice,
- defrost log: start and length of the last finished defrost, kept in
  the history database across restarts,
- frontend: the chip next to the valve badge, its texts, its timer and
  the last defrost.
"""

from __future__ import annotations

import asyncio
import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_APP_DIR = Path(__file__).resolve().parent.parent / "nibepilot"
sys.path.insert(0, str(PROJECT_APP_DIR))

from backend.config_store import DEFAULT_CONFIG  # noqa: E402
from backend.entity_specs import (  # noqa: E402
    resolve_mapping_profile,
    validate_entity_candidate,
    validate_entity_for_profile,
)
from backend.ha_client import HomeAssistantClient  # noqa: E402
from backend.history_store import HistoryStore  # noqa: E402
from backend.pump_models import export_catalog_for_client  # noqa: E402

FRONTEND = PROJECT_APP_DIR / "frontend"
DEFROST_TIME = "sensor.defrosting_time_43066"


def _ent(eid, name, state, unit="", domain="sensor"):
    attrs = {"friendly_name": name}
    if unit:
        attrs["unit_of_measurement"] = unit
    return {"entity_id": eid, "domain": domain, "friendly_name": name,
            "state": state, "unit": unit, "attributes": attrs}


def _defrost_time(state="0"):
    return _ent(DEFROST_TIME, "Defrosting time", state, unit="s")


def _profile(connection_type, series, model_id):
    return resolve_mapping_profile({
        "pump_profile": {
            "connection_type": connection_type,
            "pump_series": series,
            "model_id": model_id,
            "climate_systems": 1,
        }
    })


def _make_ha_client(states_by_id):
    ha = HomeAssistantClient()
    ha.token = "test-token"
    ha.base_url = "http://ha.invalid/api"
    by_id = dict(states_by_id)

    async def fake_http(method, path, payload=None):
        if method == "GET" and path.startswith("/states/"):
            eid = path[len("/states/"):]
            if eid in by_id:
                return dict(by_id[eid])
            raise RuntimeError("404")
        if method == "GET" and path == "/states":
            return [dict(v) for v in by_id.values()]
        return {}

    ha._http = fake_http  # type: ignore[method-assign]
    return ha


def _read(defrost_state=None, mapped=True):
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    cfg["pump_profile"].update({"model_id": "f750", "pump_series": "f_series", "connection_type": "nibegw"})
    states = {}
    if mapped:
        cfg["entities"]["defrosting_time"] = DEFROST_TIME
        if defrost_state is not None:
            states[DEFROST_TIME] = _defrost_time(defrost_state)
    tel, _ = asyncio.run(_make_ha_client(states).read_telemetry(cfg))
    return tel


class TestDefrostingTimeValidation(unittest.TestCase):
    def test_43066_passes_nibegw_validation(self):
        ok, why = validate_entity_for_profile("defrosting_time", _defrost_time(), _profile("nibegw", "f_series", "f750"))
        self.assertTrue(ok, why)

    def test_smo40_activate_43066_rejected(self):
        """On SMO 40, 43066 is "Activate" (0/1, no unit): not a defrost timer."""
        activate = _ent("sensor.activate_43066", "Activate", "0")
        self.assertFalse(validate_entity_candidate("defrosting_time", activate)[0])

    def test_time_to_defrost_and_temperature_rejected(self):
        time_to = _ent("sensor.time_to_defrosting_43066", "Time to defrosting", "40", unit="s")
        temp = _ent("sensor.defrost_temp_43066", "Defrost temp", "2.0", unit="°C")
        self.assertFalse(validate_entity_candidate("defrosting_time", time_to)[0])
        self.assertFalse(validate_entity_candidate("defrosting_time", temp)[0])

    def test_s_series_profile_does_not_accept_43066(self):
        ok, _ = validate_entity_for_profile("defrosting_time", _defrost_time(), _profile("modbus_tcp", "s_series", "s735"))
        self.assertFalse(ok)


class TestDefrostingTimeDiscovery(unittest.TestCase):
    def test_nibegw_discovers_43066(self):
        ents = [
            _ent("sensor.bt1_outdoor_temperature_40004", "BT1 Outdoor Temperature", "-2.0", unit="°C"),
            _ent("sensor.alarm_number_45001", "Alarm number", "0"),
            _defrost_time("0"),
        ]
        ha = HomeAssistantClient()
        res = asyncio.run(ha.auto_discover(
            connection_type="nibegw", pump_series="f_series", model_id="f750", climate_systems=1, entities=ents))
        m = {**(res.get("matched_entities") or {}), **(res.get("gated_matched_entities") or {})}
        self.assertEqual(m.get("defrosting_time"), DEFROST_TIME)
        # The S-series boolean must not take the seconds counter.
        self.assertNotEqual(m.get("defrosting"), DEFROST_TIME)

    def test_catalog_hint_and_default(self):
        self.assertEqual(export_catalog_for_client()["registers"]["nibegw"]["defrosting_time"], "43066")
        self.assertEqual(DEFAULT_CONFIG["entities"]["defrosting_time"], "")


class TestDefrostingTimeTelemetry(unittest.TestCase):
    def test_above_zero_is_defrost(self):
        tel = _read("125")
        self.assertEqual(tel["defrosting_time"], 125.0)
        self.assertIs(tel["defrosting"], True)
        # Shown calmly as a pump notice, never as an alarm.
        self.assertFalse(tel["alarm_active"])
        self.assertTrue(tel["alarm_notice"])
        self.assertEqual(tel["pump_notice_en"], "Defrosting in progress")

    def test_zero_is_no_defrost(self):
        tel = _read("0")
        self.assertEqual(tel["defrosting_time"], 0.0)
        self.assertIs(tel["defrosting"], False)
        self.assertFalse(tel["alarm_notice"])

    def test_unmapped_or_unavailable_is_unknown(self):
        self.assertIsNone(_read(mapped=False)["defrosting"])
        tel = _read("unavailable")
        self.assertIsNone(tel["defrosting_time"])
        self.assertIsNone(tel["defrosting"])


class TestDefrostFrontend(unittest.TestCase):
    def test_chip_next_to_valve_badge(self):
        html = (FRONTEND / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="defrostBadge"', html)
        self.assertLess(html.index('id="defrostBadge"'), html.index('id="priorityBadge"'))

    def test_texts_in_swedish_and_english(self):
        src = (FRONTEND / "i18n.js").read_text(encoding="utf-8")
        self.assertIn('sch_defrost_active: "❄ Avfrostning pågår"', src)
        self.assertIn('sch_defrost_active: "❄ Defrosting"', src)
        self.assertIn('sch_defrost_last: "❄ Senaste avfrostning"', src)
        self.assertIn('sch_defrost_last: "❄ Last defrost"', src)

    def test_forms_offer_the_entity(self):
        src = (FRONTEND / "js" / "forms.js").read_text(encoding="utf-8")
        self.assertIn('"defrosting_time"', src)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_badge(self):
        # Fixed "now" and TZ so the last-defrost time is stable.
        now_ms = 1797163200000  # 2026-12-13 13:00 Europe/Stockholm
        script = (
            "globalThis.window = globalThis;"
            "require(process.argv[1]);"
            "const f = window.NibePilot.defrostBadge;"
            "const t = (k) => k;"
            f"const now = {now_ms};"
            "const cases = ["
            "  [{defrosting: true, defrosting_time: 125}, 'sv'],"
            "  [{defrosting: true, defrosting_time: 7.9}, 'sv'],"
            "  [{defrosting: true, defrosting_time: null}, 'sv'],"
            "  [{defrosting: false, defrosting_time: 0}, 'sv'],"
            "  [{defrosting: null}, 'sv'],"
            "  [{defrosting: false, last_defrost_start_ts: now / 1000 - 3600, last_defrost_duration_s: 370}, 'sv'],"
            "  [{defrosting: false, last_defrost_start_ts: now / 1000 - 86400, last_defrost_duration_s: 30}, 'en'],"
            "  [{defrosting: true, defrosting_time: 60, last_defrost_start_ts: now / 1000 - 3600, last_defrost_duration_s: 370}, 'sv'],"
            "];"
            "console.log(JSON.stringify(cases.map(([c, l]) => f(c, t, l, now))));"
        )
        out = subprocess.run(
            ["node", "-e", script, str(FRONTEND / "js" / "schematic.js")],
            capture_output=True, text=True, check=True, timeout=30,
            env={**os.environ, "TZ": "Europe/Stockholm"},
        ).stdout
        self.assertEqual(json.loads(out), [
            {"text": "sch_defrost_active · 2:05", "active": True},
            {"text": "sch_defrost_active · 0:07", "active": True},
            {"text": "sch_defrost_active", "active": True},
            {"text": "", "active": False},
            {"text": "", "active": False},
            {"text": "sch_defrost_last 12:00 · 6 min", "active": False},
            {"text": "sch_defrost_last 12 Dec 13:00 · < 1 min", "active": False},
            {"text": "sch_defrost_active · 1:00", "active": True},
        ])


class TestDefrostLog(unittest.TestCase):
    """Start and length of the last finished defrost, kept in the history DB."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.hs = HistoryStore(data_dir=self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _feed(self, samples):
        res = None
        for now, secs in samples:
            res = self.hs.track_defrost({"defrosting_time": secs}, now=now)
        return res

    def test_no_defrost_yet(self):
        self.assertEqual(self._feed([(1000.0, 0.0)]),
                         {"last_defrost_start_ts": None, "last_defrost_duration_s": None})

    def test_finished_defrost_has_start_and_length(self):
        res = self._feed([(1000.0, 0.0), (1060.0, 40.0), (1120.0, 100.0), (1180.0, 160.0), (1240.0, 0.0)])
        self.assertEqual(res, {"last_defrost_start_ts": 1020.0, "last_defrost_duration_s": 160.0})

    def test_ongoing_defrost_keeps_the_previous_one(self):
        res = self._feed([(1060.0, 40.0), (1120.0, 0.0), (5000.0, 30.0)])
        self.assertEqual(res["last_defrost_start_ts"], 1020.0)
        self.assertEqual(res["last_defrost_duration_s"], 40.0)

    def test_unknown_value_changes_nothing(self):
        res = self._feed([(1060.0, 40.0), (1120.0, None), (1180.0, 0.0)])
        self.assertEqual(res, {"last_defrost_start_ts": 1020.0, "last_defrost_duration_s": 40.0})

    def test_counter_restart_without_zero_is_a_new_defrost(self):
        res = self._feed([(1060.0, 40.0), (1120.0, 100.0), (4000.0, 50.0), (4060.0, 0.0)])
        self.assertEqual(res, {"last_defrost_start_ts": 3950.0, "last_defrost_duration_s": 50.0})

    def test_survives_restart(self):
        self._feed([(1060.0, 40.0), (1120.0, 100.0)])
        hs2 = HistoryStore(data_dir=self._tmp.name)
        res = hs2.track_defrost({"defrosting_time": 0.0}, now=1180.0)
        self.assertEqual(res, {"last_defrost_start_ts": 1020.0, "last_defrost_duration_s": 100.0})

    def test_defrost_missed_while_off_is_not_merged(self):
        """Off during the end of one defrost and the start of the next."""
        res = self._feed([(1060.0, 40.0), (9000.0, 200.0), (9060.0, 0.0)])
        self.assertEqual(res, {"last_defrost_start_ts": 8800.0, "last_defrost_duration_s": 200.0})

if __name__ == "__main__":
    unittest.main()
