"""COP for F730/F750 over NibeGW (display only).

Two measures:

- instant COP from the air side, with the formula from the user's own
  Home Assistant helper: ((BT20 - BT21) x air flow 40050 x 0.000365 +
  compressor input 43141) / 43141, hidden when the compressor is stopped
  or a defrost runs, marked as settling for 10 minutes after a start,
- energy COP from the pump's counters (heat 44308/44306, compressor
  energy 43144/43305): rolling 24 h and per window, split into heating
  and hot water.

The tests cover the formulas, validation and discovery of the six new
entities, telemetry (units), the history database (24 h, per day, per
window, a counter that goes back), the stats the UI reads, and the
frontend texts and the schematic line.
"""

from __future__ import annotations

import asyncio
import copy
import json
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

PROJECT_APP_DIR = Path(__file__).resolve().parent.parent / "nibepilot"
sys.path.insert(0, str(PROJECT_APP_DIR))

from backend import cop  # noqa: E402
from backend.config_store import DEFAULT_CONFIG  # noqa: E402
from backend.entity_specs import (  # noqa: E402
    resolve_mapping_profile,
    validate_entity_candidate,
    validate_entity_for_profile,
)
from backend.ha_client import HomeAssistantClient  # noqa: E402
from backend.history_store import HistoryStore  # noqa: E402
from backend.main import NibePilotApp  # noqa: E402
from backend.pump_models import cop_available, export_catalog_for_client  # noqa: E402

FRONTEND = PROJECT_APP_DIR / "frontend"

# Entity ids as the nibe_heatpump integration names them on an F750.
IDS = {
    "compressor_power": "sensor.compr_in_power_43141",
    "air_flow": "sensor.eb100_bs1_air_flow_40050",
    "heat_energy_cpr": "sensor.heat_meter_heat_cpr_ep14_44308",
    "heat_energy_hw_cpr": "sensor.heat_meter_hw_cpr_ep14_44306",
    "compressor_energy_total": "sensor.compr_energy_total_43144",
    "compressor_energy_hw": "sensor.compr_energy_hw_43305",
}


def _ent(eid, name, state, unit="", domain="sensor", device_class=""):
    attrs = {"friendly_name": name}
    if unit:
        attrs["unit_of_measurement"] = unit
    if device_class:
        attrs["device_class"] = device_class
    return {"entity_id": eid, "domain": domain, "friendly_name": name,
            "state": state, "unit": unit, "device_class": device_class, "attributes": attrs}


def _states(**over):
    vals = {
        "compressor_power": ("0.80", "kW", "compr. in power"),
        "air_flow": ("180", "m³/h", "EB100-BS1 Air flow"),
        "heat_energy_cpr": ("12000.5", "kWh", "Heat Meter - Heat Cpr EP14"),
        "heat_energy_hw_cpr": ("4000.0", "kWh", "Heat Meter - HW Cpr EP14"),
        "compressor_energy_total": ("5500.25", "kWh", "Compr. energy total"),
        "compressor_energy_hw": ("1800.0", "kWh", "Compr. energy HW"),
    }
    vals.update(over)
    return {IDS[k]: _ent(IDS[k], name, st, unit=u) for k, (st, u, name) in vals.items()}


def _profile(connection_type="nibegw", series="f_series", model_id="f750"):
    return resolve_mapping_profile({
        "pump_profile": {"connection_type": connection_type, "pump_series": series,
                         "model_id": model_id, "climate_systems": 1}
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


def _f750_cfg(mapped=True):
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    cfg["pump_profile"].update({"model_id": "f750", "pump_series": "f_series", "connection_type": "nibegw"})
    if mapped:
        cfg["entities"].update(IDS)
    return cfg


def _tel(**kw):
    base = {"compressor_power": 0.8, "air_flow": 180.0, "exhaust_temp": 21.0, "extract_temp": 3.0,
            "defrosting": False}
    base.update(kw)
    return base


class TestInstantAirCop(unittest.TestCase):
    def test_formula_matches_the_ha_helper(self):
        # (21 - 3) x 180 x 0.000365 = 1.1826 kW from the air, + 0.8 kW in.
        self.assertEqual(cop.instant_air_cop(_tel()), round((18 * 180 * 0.000365 + 0.8) / 0.8, 2))
        self.assertEqual(cop.AIR_KW_PER_M3H_K, 0.000365)

    def test_hidden_when_stopped_defrosting_or_missing(self):
        self.assertIsNone(cop.instant_air_cop(_tel(compressor_power=0.0)))
        self.assertIsNone(cop.instant_air_cop(_tel(compressor_power=0.05)))
        self.assertIsNone(cop.instant_air_cop(_tel(defrosting=True)))
        self.assertIsNone(cop.instant_air_cop(_tel(air_flow=None)))
        self.assertIsNone(cop.instant_air_cop(_tel(exhaust_temp=None)))
        # Air not cooled: the formula says nothing useful.
        self.assertIsNone(cop.instant_air_cop(_tel(extract_temp=21.0)))
        self.assertIsNone(cop.instant_air_cop(_tel(extract_temp=22.0)))

    def test_settling_after_a_start(self):
        tr = cop.InstantCopTracker()
        self.assertEqual(tr.update(_tel(compressor_power=0.0), 1000.0),
                         {"cop_instant_air": None, "cop_instant_settling": False})
        first = tr.update(_tel(), 1060.0)
        self.assertIsNotNone(first["cop_instant_air"])
        self.assertTrue(first["cop_instant_settling"])
        self.assertTrue(tr.update(_tel(), 1060.0 + cop.SETTLE_SECONDS - 1)["cop_instant_settling"])
        self.assertFalse(tr.update(_tel(), 1060.0 + cop.SETTLE_SECONDS)["cop_instant_settling"])
        # A stop resets it; the next start settles again.
        tr.update(_tel(compressor_power=0.0), 5000.0)
        self.assertTrue(tr.update(_tel(), 5060.0)["cop_instant_settling"])


class TestSplitCop(unittest.TestCase):
    def test_heating_hot_water_and_total(self):
        res = cop.split_cop({"heat_cpr": 30.0, "heat_hw": 8.0, "elec_total": 12.0, "elec_hw": 4.0})
        self.assertEqual(res["cop"], round(38.0 / 12.0, 2))
        self.assertEqual(res["heating"]["cop"], 3.75)
        self.assertEqual(res["hot_water"]["cop"], 2.0)
        self.assertEqual(res["heating"]["elec_kwh"], 8.0)

    def test_missing_or_tiny_electricity_gives_none(self):
        res = cop.split_cop({"heat_cpr": 1.0, "heat_hw": None, "elec_total": 0.4, "elec_hw": None})
        self.assertIsNone(res["cop"])
        self.assertIsNone(res["heating"]["cop"])
        self.assertIsNone(res["hot_water"]["cop"])
        self.assertIsNone(cop.cop_ratio(0.1, 0.01))


class TestCopEntities(unittest.TestCase):
    def test_validation_on_nibegw(self):
        for key, eid in IDS.items():
            ok, why = validate_entity_for_profile(key, _states()[eid], _profile())
            self.assertTrue(ok, f"{key}: {why}")

    def test_wrong_kinds_rejected(self):
        temp = _ent("sensor.bt20_exhaust_air_temp_1_40025", "BT20", "21", unit="°C")
        for key in IDS:
            self.assertFalse(validate_entity_candidate(key, temp)[0], key)
        mean = _ent("sensor.compr_in_power_mean_43375", "compr. in power mean", "0.7", unit="kW")
        self.assertFalse(validate_entity_candidate("compressor_power", mean)[0])
        unfiltered = _ent("sensor.eb100_bs1_air_flow_unfiltered_40051", "Air flow unfiltered", "180", unit="m³/h")
        self.assertFalse(validate_entity_candidate("air_flow", unfiltered)[0])
        power = _ent("sensor.compr_in_power_43141", "compr. in power", "0.8", unit="kW")
        self.assertFalse(validate_entity_candidate("compressor_energy_total", power)[0])

    def test_nibegw_discovery(self):
        ents = [
            _ent("sensor.bt1_outdoor_temperature_40004", "BT1 Outdoor Temperature", "-2.0", unit="°C"),
            *_states().values(),
            _ent("sensor.compr_in_power_mean_43375", "compr. in power mean", "0.7", unit="kW"),
        ]
        res = asyncio.run(HomeAssistantClient().auto_discover(
            connection_type="nibegw", pump_series="f_series", model_id="f750", climate_systems=1, entities=ents))
        m = {**(res.get("matched_entities") or {}), **(res.get("gated_matched_entities") or {})}
        for key, eid in IDS.items():
            self.assertEqual(m.get(key), eid, key)

    def test_catalog_hints_and_defaults(self):
        hints = export_catalog_for_client()["registers"]["nibegw"]
        self.assertEqual(hints["compressor_power"], "43141")
        self.assertEqual(hints["heat_energy_cpr"], "44308")
        self.assertEqual(hints["compressor_energy_hw"], "43305")
        for key in IDS:
            self.assertEqual(DEFAULT_CONFIG["entities"][key], "")


class TestCopTelemetry(unittest.TestCase):
    def _read(self, states):
        tel, _ = asyncio.run(_make_ha_client(states).read_telemetry(_f750_cfg()))
        return tel

    def test_values_read(self):
        tel = self._read(_states())
        self.assertEqual(tel["compressor_power"], 0.8)
        self.assertEqual(tel["air_flow"], 180.0)
        self.assertEqual(tel["heat_energy_cpr"], 12000.5)
        self.assertEqual(tel["compressor_energy_total"], 5500.25)

    def test_wh_and_w_are_scaled(self):
        tel = self._read(_states(
            compressor_power=("800", "W", "compr. in power"),
            heat_energy_cpr=("12000500", "Wh", "Heat Meter - Heat Cpr EP14"),
        ))
        self.assertEqual(tel["compressor_power"], 0.8)
        self.assertAlmostEqual(tel["heat_energy_cpr"], 12000.5)

    def test_unavailable_is_none(self):
        tel = self._read(_states(compressor_power=("unavailable", "kW", "compr. in power")))
        self.assertIsNone(tel["compressor_power"])


def _counter_tel(heat, hw, elec, elec_hw):
    return {"heat_energy_cpr": heat, "heat_energy_hw_cpr": hw,
            "compressor_energy_total": elec, "compressor_energy_hw": elec_hw}


class TestCopHistory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.hs = HistoryStore(data_dir=self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_rolling_24h(self):
        now = time.time()
        self.hs._record_cop_counters(_counter_tel(1000.0, 500.0, 400.0, 150.0), now - 23 * 3600, "UTC")
        self.hs._record_cop_counters(_counter_tel(1030.0, 508.0, 412.0, 154.0), now - 60, "UTC")
        res = self.hs.cop_24h(now)
        self.assertEqual(res["cop"], round(38.0 / 12.0, 2))
        self.assertEqual(res["heating"]["cop"], 3.75)
        self.assertEqual(res["hot_water"]["cop"], 2.0)
        self.assertAlmostEqual(res["hours"], 23.0, delta=0.1)
        # Samples older than 24 h are not used.
        self.assertIsNone(self.hs.cop_24h(now + 2 * 86400))

    def test_windows_from_daily_deltas(self):
        tz = "UTC"
        today = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)
        heat, hw, elec, ehw = 1000.0, 500.0, 400.0, 150.0
        # 3 days, 20 kWh heating heat on 6 kWh heating electricity and
        # 4 kWh hot-water heat on 2 kWh per day.
        for back in (2, 1, 0):
            day = today - timedelta(days=back)
            for hour in (1, 23):
                ts = day.replace(hour=hour).timestamp()
                if back == 0 and hour == 23:
                    ts = time.time()
                self.hs._record_cop_counters(_counter_tel(heat, hw, elec, ehw), ts, tz)
                heat, hw, elec, ehw = heat + 10.0, hw + 2.0, elec + 4.0, ehw + 1.0
        wins = self.hs.get_cop_windows(tz)
        w7 = wins["7d"]
        self.assertEqual(w7["days_measured"], 3)
        self.assertFalse(w7["complete"])
        # Per day: own max minus the previous day's max (first day: own min).
        # Day 1: 10/2/4/1, days 2 and 3: 20/4/8/2 -> 50 / 10 / 20 / 5.
        self.assertEqual(w7["heating"]["heat_kwh"], 50.0)
        self.assertEqual(w7["hot_water"]["heat_kwh"], 10.0)
        self.assertEqual(w7["elec_kwh"], 20.0)
        self.assertEqual(w7["kwh"], 60.0)
        self.assertEqual(w7["cop"], 3.0)
        self.assertEqual(w7["heating"]["cop"], round(50.0 / 15.0, 2))
        self.assertEqual(w7["hot_water"]["cop"], 2.0)
        for key in ("kwh", "days_measured", "days_total", "complete", "cost_sek", "cost_complete",
                    "prev_kwh", "prev_cost_sek", "prev_days_measured", "prev_complete",
                    "diff_kwh", "diff_cost_sek", "diff_pct", "cop", "heat_kwh", "elec_kwh"):
            self.assertIn(key, w7)
        self.assertIsNone(w7["cost_sek"])
        self.assertIsNone(w7["prev_kwh"])

    def test_counter_going_back_is_skipped(self):
        tz = "UTC"
        t0 = time.time()
        self.hs._record_cop_counters(_counter_tel(1000.0, 500.0, 400.0, 150.0), t0 - 2 * 86400, tz)
        self.hs._record_cop_counters(_counter_tel(10.0, 5.0, 4.0, 1.0), t0, tz)
        deltas = self.hs.cop_day_deltas()
        self.assertIsNone(deltas[-1]["heat_cpr"])
        self.assertIsNone(self.hs.get_cop_windows(tz)["7d"]["cop"])

    def test_record_sample_stores_counters(self):
        tel = {**_counter_tel(1.0, 2.0, 3.0, 4.0), "compressor_freq": 0}
        self.hs.record_sample(tel, {}, min_interval_sec=0, tz_name="UTC")
        self.assertEqual(len(self.hs.cop_day_deltas()), 1)


class TestCopStats(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = NibePilotApp(data_dir=self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_available_only_with_all_four_counters(self):
        self.assertFalse(cop_available(_f750_cfg(mapped=False)))
        self.assertTrue(cop_available(_f750_cfg()))
        cfg = _f750_cfg()
        cfg["entities"]["compressor_energy_hw"] = ""
        self.assertFalse(cop_available(cfg))

    def test_stats_carry_cop(self):
        self.app.config_store.update({
            "pump_profile": {"model_id": "f750", "pump_series": "f_series", "connection_type": "nibegw"},
            "entities": dict(IDS),
        })
        now = time.time()
        hs = self.app.history_store
        hs._record_cop_counters(_counter_tel(1000.0, 500.0, 400.0, 150.0), now - 3600 * 5, None)
        hs._record_cop_counters(_counter_tel(1030.0, 508.0, 412.0, 154.0), now - 30, None)
        stats = self.app._stats_24h()
        self.assertTrue(stats["cop_available"])
        self.assertEqual(stats["cop_24h"], round(38.0 / 12.0, 2))
        self.assertEqual(stats["cop_24h_detail"]["heating"]["cop"], 3.75)
        self.assertIsNotNone(stats["cop_windows"]["7d"]["cop"])

    def test_stats_without_counters_stay_hidden(self):
        self.app.config_store.update({
            "pump_profile": {"model_id": "f750", "pump_series": "f_series", "connection_type": "nibegw"},
            "entities": {"compressor_power": IDS["compressor_power"], "air_flow": IDS["air_flow"]},
        })
        stats = self.app._stats_24h()
        self.assertFalse(stats["cop_available"])
        self.assertIsNone(stats["cop_24h"])
        self.assertIsNone(stats["cop_windows"])


class TestCopFrontend(unittest.TestCase):
    def test_texts_in_swedish_and_english(self):
        src = (FRONTEND / "i18n.js").read_text(encoding="utf-8")
        for key in ("cop_split", "cop_counter_note", "sch_cop_instant_tip"):
            self.assertEqual(src.count(f"    {key}: "), 2, key)

    def test_forms_offer_the_entities(self):
        src = (FRONTEND / "js" / "forms.js").read_text(encoding="utf-8")
        for key in IDS:
            self.assertIn(f'["pumps", "{key}"', src)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_schematic_line(self):
        script = (
            "globalThis.window = globalThis;"
            "require(process.argv[1]);"
            "const f = window.NibePilot.instantCopText;"
            "const fmt = (v, d) => Number(v).toFixed(d);"
            "console.log(JSON.stringify(["
            "  f({cop_instant_air: 3.42, cop_instant_settling: false}, fmt),"
            "  f({cop_instant_air: 2.5, cop_instant_settling: true}, fmt),"
            "  f({cop_instant_air: null}, fmt),"
            "  f({}, fmt),"
            "]));"
        )
        out = subprocess.run(
            ["node", "-e", script, str(FRONTEND / "js" / "schematic.js")],
            capture_output=True, text=True, check=True,
        ).stdout
        self.assertEqual(json.loads(out), ["COP 3.4", "COP ~2.5", "", ""])


if __name__ == "__main__":
    unittest.main()
