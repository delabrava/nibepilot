"""Fork 1.9.37.13: Overview key figures also show compressor frequency,
air flow (m3/h) and the immersion heater's power (kW), each only when its
sensor reports a value.

renderKpis() in frontend/app.js is cut out and run under Node with a stub
DOM, so the test checks the tiles that are actually rendered."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent / "nibepilot" / "frontend"
NODE = shutil.which("node")

_HARNESS = r"""
const fs = require("fs");
const vm = require("vm");
const [appPath, i18nPath, input] = process.argv.slice(2);
const src = fs.readFileSync(appPath, "utf8");
const start = src.indexOf("  function renderKpis() {");
const end = src.indexOf("\n  }\n", start);
const fnSrc = src.slice(start, end + 4);
const i18nSrc = fs.readFileSync(i18nPath, "utf8");
const data = JSON.parse(input);
const ctx = { window: {}, console };
ctx.window.window = ctx.window;
vm.createContext(ctx);
vm.runInContext("var window = this.window; var document = {}; var localStorage = {getItem(){return null}, setItem(){}};" + i18nSrc, ctx);
const NP = ctx.window.NibePilot || {};
const dict = (ctx.window.NIBEPILOT_I18N || {}).sv || {};
const els = {};
const document = { getElementById: (id) => (els[id] = els[id] || { innerHTML: "", textContent: "" }) };
const fmt = (v, d = 1, suf = "") => (v === null || v === undefined || v === "" || isNaN(Number(v)) ? "—" : Number(v).toFixed(d) + suf);
const np = {
  state: data.state,
  t: (k) => (k in dict ? dict[k] : k),
  fmt,
  hwModeName: (m) => m,
  isHwControllable: () => true,
  escapeHtml: (s) => String(s),
  renderEnergyWindows: () => {},
};
const run = new Function("NP", "document", fnSrc + "\nrenderKpis();");
run(np, document);
const html = els.kpiGrid.innerHTML;
const tiles = [...html.matchAll(/kpi-label">([^<]*)<\/div>\s*<div class="kpi-value">([^<]*)<\/div>\s*<div class="kpi-sub">([^<]*)</g)]
  .map((m) => ({ label: m[1], val: m[2], sub: m[3] }));
process.stdout.write(JSON.stringify(tiles));
"""


def _state(tel: dict, stats: dict | None = None) -> dict:
    base_tel = {"outdoor_temp": 2.5, "indoor_temp_s1": 20.6, "degree_minutes": -45,
                "current_offset_s1": -2.0, "supply_pump_speed": 40, "hotwater_top": 47.4}
    base_tel.update(tel)
    return {
        "telemetry": base_tel,
        "evaluation": {"price": {"current_price": 1.58, "avg_price": 1.63}, "hotwater": {}, "weather": {}},
        "stats24h": stats or {},
        "config": {"pump_profile": {"pump_type": "exhaust_air"}, "indoor": {"target_s1": 21.0}},
        "lang": "sv",
    }


@unittest.skipUnless(NODE, "node not installed")
class TestKpiTiles(unittest.TestCase):
    def _tiles(self, state: dict) -> dict:
        harness = Path(__file__).resolve().parent / "_kpi_harness.js"
        harness.write_text(_HARNESS, encoding="utf-8")
        try:
            out = subprocess.run(
                [NODE, str(harness), str(FRONTEND / "app.js"), str(FRONTEND / "i18n.js"), json.dumps({"state": state})],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(out.returncode, 0, out.stderr)
            out = out.stdout
        finally:
            harness.unlink(missing_ok=True)
        return {t["label"]: t for t in json.loads(out)}

    def test_new_tiles_shown_with_values(self):
        tiles = self._tiles(_state(
            {"compressor_freq": 54, "compressor_power": 1.234, "air_flow": 182.4,
             "exhaust_temp": 21.3, "extract_temp": 4.1, "heater_power": 1.5},
            {"aux_heater_kwh_24h": 3.25},
        ))
        self.assertEqual(tiles["Kompressorfrekvens"]["val"], "54 Hz")
        self.assertEqual(tiles["Kompressorfrekvens"]["sub"], "1.23 kW el in")
        self.assertEqual(tiles["Luftflöde"]["val"], "182 m³/h")
        self.assertEqual(tiles["Luftflöde"]["sub"], "BT20 21.3 → BT21 4.1 °C")
        self.assertEqual(tiles["Tillsats elpatron"]["val"], "1.5 kW")
        self.assertEqual(tiles["Tillsats elpatron"]["sub"], "24h: 3.3 kWh")
        self.assertEqual(len(tiles), 9)

    def test_order_follows_pump_tile(self):
        tiles = list(self._tiles(_state({"compressor_freq": 0, "air_flow": 150, "heater_power": 0})))
        i = tiles.index("Pumphastighet GP1 / GP2")
        self.assertEqual(tiles[i + 1:i + 4], ["Kompressorfrekvens", "Luftflöde", "Tillsats elpatron"])
        self.assertEqual(tiles[-1], "Varmvatten topp")

    def test_stopped_and_off_texts(self):
        tiles = self._tiles(_state({"compressor_freq": 0, "compressor_power": 0.0, "heater_power": 0.0}))
        self.assertEqual(tiles["Kompressorfrekvens"]["val"], "0 Hz")
        self.assertEqual(tiles["Kompressorfrekvens"]["sub"], "Står still")
        self.assertEqual(tiles["Tillsats elpatron"]["sub"], "Av")

    def test_unmapped_sensors_hide_tiles(self):
        tiles = self._tiles(_state({"compressor_freq": None, "heater_power": None}))
        for label in ("Kompressorfrekvens", "Luftflöde", "Tillsats elpatron"):
            self.assertNotIn(label, tiles)
        self.assertEqual(len(tiles), 6)


class TestI18nKeys(unittest.TestCase):
    def test_new_keys_in_both_languages(self):
        src = (FRONTEND / "i18n.js").read_text(encoding="utf-8")
        for key in ("kpi_compressor", "kpi_compressor_power_sub", "kpi_air_flow",
                    "kpi_heater_now", "kpi_last_24h", "kpi_running", "kpi_stopped", "kpi_off"):
            self.assertEqual(len(re.findall(rf"^\s+{key}:", src, re.M)), 2, key)


if __name__ == "__main__":
    unittest.main()
