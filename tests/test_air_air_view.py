"""Fork 1.9.41.3: the air-air heat pump page (read only).

NibePilot reads a mapped climate entity (e.g. a Samsung via Sensibo):
mode, setpoint, fan mode and the unit's own thermometer. The values are
stored next to BT50 in the telemetry table, changes are logged to the
decision log (category air_air), and a page of its own in the control
group of the side menu shows them. Nothing is ever written to the
air-air heat pump in this version.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_APP_DIR = Path(__file__).resolve().parent.parent / "nibepilot"
sys.path.insert(0, str(PROJECT_APP_DIR))

from backend.config_store import DEFAULT_CONFIG  # noqa: E402
from backend.entity_specs import ENTITY_SPECS, OPTIONAL_ENTITY_KEYS, validate_entity_candidate  # noqa: E402
from backend.ha_demo import DemoMixin  # noqa: E402
from backend.ha_telemetry import read_air_air_climate, read_on_off  # noqa: E402
from backend.history_store import HistoryStore  # noqa: E402
from backend.main import NibePilotApp, route_request  # noqa: E402

FRONTEND = PROJECT_APP_DIR / "frontend"
NODE = shutil.which("node")


def _climate(state="heat", temperature=20, current=21.4, fan="low"):
    return {
        "entity_id": "climate.hall",
        "state": state,
        "attributes": {
            "temperature": temperature,
            "current_temperature": current,
            "fan_mode": fan,
            "friendly_name": "Hall",
        },
    }


class TestReadClimate(unittest.TestCase):
    def test_reads_mode_setpoint_fan_and_own_sensor(self):
        out = read_air_air_climate(_climate())
        self.assertEqual(out, {"aa_mode": "heat", "aa_setpoint": 20.0, "aa_current_temp": 21.4, "aa_fan_mode": "low",
                               "aa_step": None, "aa_min": None, "aa_max": None})

    def test_unmapped_or_unavailable_gives_none(self):
        empty = {"aa_mode": None, "aa_setpoint": None, "aa_current_temp": None, "aa_fan_mode": None,
                 "aa_step": None, "aa_min": None, "aa_max": None}
        self.assertEqual(read_air_air_climate(None), empty)
        self.assertEqual(read_air_air_climate(_climate(state="unavailable")), empty)

    def test_off_mode_and_bad_values(self):
        out = read_air_air_climate(_climate(state="off", temperature="x", current=None, fan=None))
        self.assertEqual(out["aa_mode"], "off")
        self.assertIsNone(out["aa_setpoint"])
        self.assertIsNone(out["aa_current_temp"])
        self.assertIsNone(out["aa_fan_mode"])


class TestQuietHours(unittest.TestCase):
    def test_read_on_off(self):
        self.assertTrue(read_on_off({"state": "on"}))
        self.assertFalse(read_on_off({"state": "off"}))
        self.assertIsNone(read_on_off({"state": "unavailable"}))
        self.assertIsNone(read_on_off(None))

    def test_spec_read_only_boolean_domains(self):
        self.assertEqual(DEFAULT_CONFIG["entities"]["air_air_quiet_entity"], "")
        self.assertIn("air_air_quiet_entity", OPTIONAL_ENTITY_KEYS)
        self.assertEqual(ENTITY_SPECS["air_air_quiet_entity"]["access"], "read")
        ok, _ = validate_entity_candidate("air_air_quiet_entity", {"entity_id": "input_boolean.hall_ac_tysta_timmar", "state": "on"})
        self.assertTrue(ok)
        bad, _ = validate_entity_candidate("air_air_quiet_entity", {"entity_id": "sensor.x", "state": "on"})
        self.assertFalse(bad)

    def test_tile_and_field(self):
        view = (FRONTEND / "js" / "air_air_view.js").read_text(encoding="utf-8")
        forms = (FRONTEND / "js" / "forms.js").read_text(encoding="utf-8")
        self.assertIn('"Tysta timmar"', view)
        self.assertIn('["home", "air_air_quiet_entity", t("ent_air_air_quiet"), true]', forms)


class TestEntitySpec(unittest.TestCase):
    def test_default_and_optional(self):
        self.assertEqual(DEFAULT_CONFIG["entities"]["air_air_climate"], "")
        self.assertIn("air_air_climate", OPTIONAL_ENTITY_KEYS)
        self.assertEqual(ENTITY_SPECS["air_air_climate"]["access"], "read")

    def test_only_climate_domain(self):
        ok, _ = validate_entity_candidate("air_air_climate", _climate())
        self.assertTrue(ok)
        bad, _ = validate_entity_candidate("air_air_climate", {"entity_id": "sensor.hall_temp", "state": "21", "attributes": {}})
        self.assertFalse(bad)


class _Demo(DemoMixin):
    pass


class TestDemo(unittest.TestCase):
    def test_demo_values_only_when_mapped(self):
        d = _Demo()
        self.assertIsNone(d._demo_air_air({"entities": {}}, 20.5, 0)["aa_setpoint"])
        on = d._demo_air_air({"entities": {"air_air_climate": "climate.hall"}}, 20.5, 0)
        self.assertEqual(on["aa_mode"], "heat")
        self.assertEqual(on["aa_setpoint"], 20.0)
        self.assertEqual(d._demo_air_air({"entities": {"air_air_climate": "climate.hall"}}, 21.3, 0)["aa_setpoint"], 18.0)


class TestHistory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.hs = HistoryStore(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _sample(self, **aa):
        tel = {"indoor_temp_s1": 20.6, "outdoor_temp": -3.0}
        tel.update(read_air_air_climate(_climate(**aa)) if aa.get("state") != "none" else {})
        self.hs.record_sample(tel, {"mode": "active"}, min_interval_sec=0)

    def test_columns_stored(self):
        self._sample(temperature=20, current=21.4, fan="quiet")
        row = self.hs.get_history(hours=1)[-1]
        self.assertEqual(row["aa_setpoint"], 20.0)
        self.assertEqual(row["aa_current_temp"], 21.4)
        self.assertEqual(row["aa_mode"], "heat")
        self.assertEqual(row["aa_fan_mode"], "quiet")

    def test_raw_csv_has_air_air_columns(self):
        self._sample(temperature=20, current=21.4, fan="quiet")
        csv_text = self.hs.export_telemetry_csv(hours=1)
        header = csv_text.lstrip("\ufeff").splitlines()[0].split(",")
        for col in ("aa_setpoint", "aa_current_temp", "aa_mode", "aa_fan_mode"):
            self.assertIn(col, header)
        self.assertIn("quiet", csv_text.splitlines()[1])

    def test_changes_logged_not_first_sample(self):
        self._sample(temperature=18)
        self.assertEqual(self.hs.get_logs(category="air_air"), [])
        self._sample(temperature=18)
        self.assertEqual(self.hs.get_logs(category="air_air"), [])
        self._sample(temperature=20)
        logs = self.hs.get_logs(category="air_air")
        self.assertEqual(len(logs), 1)
        self.assertIn("börvärde 18 → 20 °C", logs[0]["msg_sv"])
        self.assertIn("inne 20.6 °C", logs[0]["msg_sv"])
        self._sample(temperature=20, fan="quiet")
        logs = self.hs.get_logs(category="air_air")
        self.assertEqual(len(logs), 2)
        self.assertIn("fläkt low → quiet", logs[0]["msg_sv"])

    def test_unavailable_does_not_log_or_reset(self):
        self._sample(temperature=18)
        self._sample(state="unavailable")
        self._sample(temperature=18)
        self.assertEqual(self.hs.get_logs(category="air_air"), [])

    def test_category_filter(self):
        self.hs.log_decision("active", "indoor", "x", "x")
        self._sample(temperature=18)
        self._sample(temperature=20)
        self.assertEqual({r["category"] for r in self.hs.get_logs(category="air_air")}, {"air_air"})
        self.assertGreaterEqual(len(self.hs.get_logs()), 2)

    def test_clear_only_air_air(self):
        self.hs.log_decision("active", "indoor", "inne", "indoor")
        self._sample(temperature=18)
        self._sample(temperature=20)
        self.assertEqual(self.hs.clear_logs(category="air_air"), 1)
        self.assertEqual(self.hs.get_logs(category="air_air"), [])
        self.assertEqual([r["category"] for r in self.hs.get_logs()], ["indoor"])

    def test_clear_api(self):
        async def run():
            with tempfile.TemporaryDirectory() as tmp:
                app = NibePilotApp(data_dir=tmp)
                app.history_store.log_decision("active", "air_air", "Luft-luft: manuell.", "Air-air: manual.")
                app.history_store.log_decision("active", "indoor", "Inne.", "Indoor.")
                raw = await route_request(app, "POST", "/api/air_air/log/clear", {}, b"{}")
                head, body = raw.split(b"\r\n\r\n", 1)
                self.assertIn("200", head.decode().split("\r\n")[0])
                self.assertEqual(json.loads(body)["removed"], 1)
                self.assertEqual(app.history_store.get_logs(category="air_air"), [])
                self.assertEqual(len(app.history_store.get_logs(category="indoor")), 1)
        asyncio.run(run())

    def test_api_endpoint(self):
        async def run():
            with tempfile.TemporaryDirectory() as tmp:
                app = NibePilotApp(data_dir=tmp)
                app.history_store.log_decision("active", "air_air", "Luft-luft: test.", "Air-air: test.")
                raw = await route_request(app, "GET", "/api/air_air/log", {}, b"")
                head, body = raw.split(b"\r\n\r\n", 1)
                self.assertIn("200", head.decode().split("\r\n")[0])
                data = json.loads(body)
                self.assertEqual([r["msg_sv"] for r in data["logs"]], ["Luft-luft: test."])
        asyncio.run(run())


class TestFrontendStatic(unittest.TestCase):
    def test_page_in_control_group(self):
        html = (FRONTEND / "index.html").read_text(encoding="utf-8")
        ctrl = html.index('data-i18n="nav_grp_control"')
        sys_grp = html.index('data-i18n="nav_grp_system"')
        tab = html.index('data-tab="airair"')
        self.assertTrue(ctrl < tab < sys_grp)
        self.assertIn('id="pane-airair"', html)
        self.assertIn('id="airAirChartCanvas"', html)
        self.assertIn('src="./js/air_air_view.js"', html)
        self.assertIn('id="btnAirAirClearLog"', html)

    def test_i18n_both_languages(self):
        i18n = (FRONTEND / "i18n.js").read_text(encoding="utf-8")
        for key in ("tab_airair", "intro_airair_title", "intro_airair_sub", "card_airair_chart",
                    "sub_airair_chart", "card_airair_log", "sub_airair_log", "ent_air_air", "ent_air_air_quiet",
                    "btn_airair_clear_log", "airair_clear_confirm",
                    "leg_air_air_setpoint"):
            self.assertEqual(i18n.count(f"    {key}:"), 2, key)

    def test_entity_field_and_picker(self):
        forms = (FRONTEND / "js" / "forms.js").read_text(encoding="utf-8")
        picker = (FRONTEND / "js" / "entity_picker.js").read_text(encoding="utf-8")
        self.assertIn('["home", "air_air_climate", t("ent_air_air"), true]', forms)
        self.assertIn('entKey === "air_air_climate"', picker)

    def test_never_writes(self):
        view = (FRONTEND / "js" / "air_air_view.js").read_text(encoding="utf-8")
        # The only POST is clearing NibePilot's own change log (1.9.41.5).
        self.assertEqual(view.count('"POST"'), 1)
        self.assertIn('NP.api("air_air/log/clear", "POST"', view)
        self.assertNotIn("set_temperature", view)
        self.assertNotIn("climate/", view)


_HARNESS = r"""
const fs = require("fs");
const vm = require("vm");
const ctx = { window: {}, console };
ctx.window.NibePilot = {};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);
const NP = ctx.window.NibePilot;
const rows = JSON.parse(process.argv[3]);
process.stdout.write(JSON.stringify({ n: NP.airAirSetpointChanges24h(rows) }));
"""


@unittest.skipUnless(NODE, "node not installed")
class TestChangeCount(unittest.TestCase):
    def _count(self, rows):
        harness = Path(tempfile.mkdtemp()) / "aa_harness.js"
        harness.write_text(_HARNESS, encoding="utf-8")
        try:
            out = subprocess.run([NODE, str(harness), str(FRONTEND / "js" / "air_air_view.js"), json.dumps(rows)],
                                 capture_output=True, text=True, timeout=30)
        finally:
            shutil.rmtree(harness.parent, ignore_errors=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)["n"]

    def test_counts_setpoint_changes_last_24h(self):
        t = 200000
        rows = [
            {"ts": t - 90000, "aa_setpoint": 20},  # older than 24 h
            {"ts": t - 80000, "aa_setpoint": 18},
            {"ts": t - 70000, "aa_setpoint": None},
            {"ts": t - 60000, "aa_setpoint": 20},
            {"ts": t - 50000, "aa_setpoint": 20},
            {"ts": t, "aa_setpoint": 18},
        ]
        self.assertEqual(self._count(rows), 2)
        self.assertEqual(self._count([]), 0)


if __name__ == "__main__":
    unittest.main()
