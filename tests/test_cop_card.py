"""Fork 1.9.41.2: COP card on the Overview.

The card compares the air-side COP with the COP from the pump's energy
counters in a bar chart with the periods 24h / week / month / year.

Backend: the air-side heat and the compressor electricity are integrated
per sample into hourly sums (cop_air_hourly), the counters give hourly
deltas from the samples and daily deltas from the daily table, and
/api/cop/history returns both per bar plus totals for the period.

Frontend: the card sits after "Energi och kostnad", is marked experimental,
has the four period tabs and ?-help with the texts from CHANGELOG-fork
part 4, and is hidden when neither measure is mapped.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

PROJECT_APP_DIR = Path(__file__).resolve().parent.parent / "nibepilot"
sys.path.insert(0, str(PROJECT_APP_DIR))

from backend import cop  # noqa: E402
from backend.history_store import HistoryStore  # noqa: E402
from backend.main import NibePilotApp, route_request  # noqa: E402

FRONTEND = PROJECT_APP_DIR / "frontend"
NODE = shutil.which("node")
TZ = "UTC"

AIR_IDS = {
    "compressor_power": "sensor.compr_in_power_43141",
    "air_flow": "sensor.eb100_bs1_air_flow_40050",
    "exhaust_temp": "sensor.bt20_exhaust_air_temp_1_40025",
    "extract_temp": "sensor.bt21_vented_air_temp_1_40026",
}
COUNTER_IDS = {
    "heat_energy_cpr": "sensor.heat_meter_heat_cpr_ep14_44308",
    "heat_energy_hw_cpr": "sensor.heat_meter_hw_cpr_ep14_44306",
    "compressor_energy_total": "sensor.compr_energy_total_43144",
    "compressor_energy_hw": "sensor.compr_energy_hw_43305",
}


def _air(power=0.6, flow=180.0, t_in=22.0, t_out=3.0, **kw):
    out = {"compressor_power": power, "air_flow": flow, "exhaust_temp": t_in, "extract_temp": t_out}
    out.update(kw)
    return out


def _counters(heat, hw, elec, elec_hw):
    return {"heat_energy_cpr": heat, "heat_energy_hw_cpr": hw,
            "compressor_energy_total": elec, "compressor_energy_hw": elec_hw}


def _hour_start(now: float) -> float:
    return datetime.fromtimestamp(now, timezone.utc).replace(minute=0, second=0, microsecond=0).timestamp()


class TestAirSidePower(unittest.TestCase):
    def test_parts_match_the_changelog_example(self):
        air_kw, elec = cop.air_side_power(_air(t_in=22.0, t_out=3.0))
        self.assertAlmostEqual(air_kw, 180 * 19 * 0.000365, places=6)
        self.assertEqual(elec, 0.6)

    def test_stopped_defrost_and_missing(self):
        self.assertEqual(cop.air_side_power(_air(power=0.0)), (0.0, 0.0))
        self.assertEqual(cop.air_side_power(_air(defrosting=True)), (0.0, 0.6))
        self.assertEqual(cop.air_side_power(_air(t_in=2.0, t_out=3.0)), (0.0, 0.6))
        self.assertIsNone(cop.air_side_power(_air(flow=None)))

    def test_period_cop_from_sums(self):
        p = cop.air_period(1.25, 0.6)
        self.assertEqual(p["cop"], round(1.85 / 0.6, 2))
        self.assertIsNone(cop.air_period(None, None)["cop"])
        self.assertIsNone(cop.air_period(0.01, 0.01)["cop"])  # under 0.05 kWh

    def test_mapped(self):
        self.assertTrue(cop.air_cop_mapped({"entities": AIR_IDS}))
        self.assertFalse(cop.air_cop_mapped({"entities": {**AIR_IDS, "air_flow": ""}}))


class TestCopHistoryStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.hs = HistoryStore(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_air_integrated_per_hour(self):
        now = time.time()
        t0 = _hour_start(now) - 3 * 3600  # three full hours back
        for i in range(61):
            self.hs._record_cop_air(_air(), t0 + i * 60, TZ)
        res = self.hs.get_cop_history("24h", tz_name=TZ, now=now)
        # 60 one-minute steps at 0.6 kW; each step goes to the hour of its later sample.
        self.assertAlmostEqual(res["total"]["air"]["elec_kwh"], 0.6, places=2)
        self.assertEqual(res["total"]["air"]["cop"], round((180 * 19 * 0.000365 + 0.6) / 0.6, 2))
        bar = [b for b in res["bars"] if b["air"]["cop"] is not None]
        self.assertEqual(len(bar), 1)  # the single step in the next hour is under 0.05 kWh

    def test_gap_adds_nothing(self):
        now = time.time()
        t0 = now - 7200
        self.hs._record_cop_air(_air(), t0, TZ)
        self.hs._record_cop_air(_air(), t0 + 3600, TZ)  # 1 h gap
        res = self.hs.get_cop_history("24h", tz_name=TZ, now=now)
        self.assertIsNone(res["total"]["air"]["cop"])

    def test_missing_input_breaks_the_chain(self):
        now = time.time()
        t0 = now - 600
        self.hs._record_cop_air(_air(), t0, TZ)
        self.hs._record_cop_air(_air(flow=None), t0 + 60, TZ)
        self.hs._record_cop_air(_air(), t0 + 120, TZ)
        with self.hs._conn_ctx() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) AS c FROM cop_air_hourly").fetchone()["c"], 0)

    def test_energy_hourly_bars_from_samples(self):
        now = time.time()
        t0 = _hour_start(now) - 2 * 3600
        heat = elec = 0.0
        for i in range(0, 121, 5):
            self.hs._record_cop_counters(_counters(1000 + heat, 200.0, 400 + elec, 80.0), t0 + i * 60, TZ)
            heat += 0.1
            elec += 0.03
        res = self.hs.get_cop_history("24h", tz_name=TZ, now=now)
        self.assertEqual(len(res["bars"]), 24)
        filled = [b for b in res["bars"] if b["energy"]["cop"] is not None]
        self.assertEqual(len(filled), 2)
        self.assertAlmostEqual(filled[0]["energy"]["cop"], 3.33, places=1)
        self.assertAlmostEqual(res["total"]["energy"]["cop"], 3.33, places=1)
        self.assertIn("heating", res["total"]["energy"])

    def test_counter_going_back_is_skipped(self):
        now = time.time()
        self.hs._record_cop_counters(_counters(1000.0, 200.0, 400.0, 80.0), now - 600, TZ)
        self.hs._record_cop_counters(_counters(10.0, 2.0, 4.0, 1.0), now - 300, TZ)
        res = self.hs.get_cop_history("24h", tz_name=TZ, now=now)
        self.assertIsNone(res["total"]["energy"]["cop"])

    def test_period_shapes(self):
        now = time.time()
        today = datetime.fromtimestamp(now, timezone.utc).date()
        self.assertEqual(len(self.hs.get_cop_history("week", tz_name=TZ, now=now)["bars"]), 7)
        month = self.hs.get_cop_history("month", tz_name=TZ, now=now)["bars"]
        self.assertEqual(len(month), 30)
        self.assertEqual(month[-1]["key"], today.strftime("%Y-%m-%d"))
        year = self.hs.get_cop_history("year", tz_name=TZ, now=now)["bars"]
        self.assertEqual(len(year), 12)
        self.assertEqual(year[-1]["key"], today.strftime("%Y-%m"))
        self.assertEqual(len({b["key"] for b in year}), 12)
        with self.assertRaises(ValueError):
            self.hs.get_cop_history("decade", tz_name=TZ, now=now)

    def test_daily_and_monthly_from_both_sources(self):
        now = time.time()
        for back in (1, 0):
            day0 = now - back * 86400
            self.hs._record_cop_counters(_counters(1000 + 30 * (1 - back), 200 + 6 * (1 - back),
                                                   400 + 11 * (1 - back), 80 + 2.5 * (1 - back)), day0, TZ)
        for i in range(31):
            self.hs._record_cop_air(_air(), now - 3000 + i * 60, TZ)
        week = self.hs.get_cop_history("week", tz_name=TZ, now=now)
        today = week["bars"][-1]
        self.assertEqual(today["energy"]["cop"], round(36 / 11, 2))
        self.assertIsNotNone(today["air"]["cop"])
        year = self.hs.get_cop_history("year", tz_name=TZ, now=now)
        self.assertIsNotNone(year["total"]["energy"]["cop"])
        self.assertIsNotNone(year["total"]["air"]["cop"])

    def test_record_sample_integrates_air(self):
        tel = {**_air(), "compressor_freq": 60}
        self.hs.record_sample(tel, {}, min_interval_sec=0, tz_name=TZ)
        self.hs._last_air_ts -= 60  # as if the previous sample was a minute ago
        self.hs.record_sample(tel, {}, min_interval_sec=0, tz_name=TZ)
        with self.hs._conn_ctx() as conn:
            row = conn.execute("SELECT SUM(elec_kwh) AS e FROM cop_air_hourly").fetchone()
        self.assertAlmostEqual(float(row["e"]), 0.6 / 60, places=4)


class TestCopApi(unittest.TestCase):
    def test_route_and_stats(self):
        async def _run():
            with tempfile.TemporaryDirectory() as tmp:
                app = NibePilotApp(data_dir=tmp)
                app.config_store.update({
                    "pump_profile": {"model_id": "f750", "pump_series": "f_series", "connection_type": "nibegw",
                                     "pump_type": "exhaust"},
                    "entities": {**AIR_IDS},
                })
                raw = await route_request(app, "GET", "/api/cop/history", {"period": ["month"]}, b"")
                head, body = raw.split(b"\r\n\r\n", 1)
                self.assertIn("200", head.decode().split("\r\n")[0])
                data = json.loads(body)
                self.assertEqual(data["period"], "month")
                self.assertEqual(len(data["bars"]), 30)
                bad = await route_request(app, "GET", "/api/cop/history", {"period": ["x"]}, b"")
                self.assertIn("400", bad.split(b"\r\n", 1)[0].decode())
                stats = app._stats_24h()
                self.assertTrue(stats["cop_air_mapped"])
                self.assertFalse(stats["cop_counters_mapped"])

        asyncio.run(_run())


_HARNESS = r"""
const fs = require("fs");
const vm = require("vm");
const [copPath, i18nPath, input] = process.argv.slice(2);
const data = JSON.parse(input);
const ctx = { console };
ctx.window = ctx;
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(i18nPath, "utf8"), ctx);
const dict = ctx.NIBEPILOT_I18N.sv;
const els = {};
const el = (id) => (els[id] = els[id] || { id, innerHTML: "", style: {}, classList: { toggle() {} }, offsetParent: null });
ctx.document = { getElementById: el, querySelectorAll: () => [], addEventListener() {} };
ctx.addEventListener = () => {};
ctx.NibePilot = {
  state: { stats24h: data.stats, lang: "sv" },
  t: (k) => (k in dict ? dict[k] : k),
  fmt: (v, d = 1) => Number(v).toFixed(d),
  escapeHtml: (s) => String(s),
  chartColors: () => ({ outdoor: "#0a8", offset: "#64e", text: "#000", muted: "#666", grid: "#eee", cross: "#000" }),
  paintLegendKeys: () => {},
  api: async () => data.history,
};
vm.runInContext(fs.readFileSync(copPath, "utf8"), ctx);
ctx.NibePilot.renderCopCard().then(() => {
  process.stdout.write(JSON.stringify({ display: el("copCard").style.display, totals: el("copTotals").innerHTML }));
});
"""


@unittest.skipUnless(NODE, "node not installed")
class TestCopCardFrontend(unittest.TestCase):
    def _render(self, stats, history=None):
        harness = Path(tempfile.mkdtemp()) / "cop_harness.js"
        harness.write_text(_HARNESS, encoding="utf-8")
        try:
            out = subprocess.run(
                [NODE, str(harness), str(FRONTEND / "js" / "cop_view.js"), str(FRONTEND / "i18n.js"),
                 json.dumps({"stats": stats, "history": history or {}})],
                capture_output=True, text=True, timeout=30,
            )
        finally:
            shutil.rmtree(harness.parent, ignore_errors=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_hidden_without_mapping(self):
        self.assertEqual(self._render({"cop_air_mapped": False, "cop_counters_mapped": False})["display"], "none")

    def test_totals_for_both_methods(self):
        part = {"cop": 3.1, "heat_kwh": 40.0, "elec_kwh": 12.9}
        hist = {"period": "24h", "bars": [], "total": {
            "air": part,
            "energy": {"cop": 2.8, "heat_kwh": 36.0, "elec_kwh": 12.9,
                       "heating": {"cop": 3.0}, "hot_water": {"cop": 2.2}},
        }}
        out = self._render({"cop_air_mapped": True, "cop_counters_mapped": True}, hist)
        self.assertEqual(out["display"], "")
        self.assertIn("Luftsidan", out["totals"])
        self.assertIn("Energiräknare", out["totals"])
        self.assertIn("3.10", out["totals"])
        self.assertIn("2.80", out["totals"])
        self.assertIn("+11 % mot energiräknarna", out["totals"])
        self.assertIn("värme 3.0 · varmvatten 2.2", out["totals"])


class TestCopCardMarkup(unittest.TestCase):
    def setUp(self):
        self.html = (FRONTEND / "index.html").read_text(encoding="utf-8")

    def test_card_after_energy_card_with_tabs_and_help(self):
        self.assertLess(self.html.index('id="energyWindowsCard"'), self.html.index('id="copCard"'))
        self.assertNotIn('id="copWindowsGrid"', self.html)
        for p in ("24h", "week", "month", "year"):
            self.assertIn(f'data-cop-period="{p}"', self.html)
        for key in ("cop.chart", "cop.air", "cop.energy"):
            self.assertIn(f'data-help-key="{key}"', self.html)
        self.assertIn('data-i18n="cop_experimental_chip"', self.html)
        self.assertIn('data-i18n="cop_experimental_note"', self.html)
        self.assertIn("./js/cop_view.js", self.html)

    def test_texts_and_help_in_both_languages(self):
        src = (FRONTEND / "i18n.js").read_text(encoding="utf-8")
        for key in ("cop_card_title", "cop_experimental_chip", "cop_experimental_note", "cop_method_air",
                    "cop_method_energy", "cop_period_week", "cop_diff", "cop_chart_empty"):
            self.assertEqual(src.count(f"    {key}: "), 2, key)
        for key in ("cop.chart", "cop.air", "cop.energy"):
            self.assertEqual(src.count(f'    "{key}": {{'), 2, key)
        # The help follows CHANGELOG-fork part 4: constant, its source and both examples.
        self.assertIn("0,000365", src)
        self.assertIn("Eltipsarens", src)
        self.assertIn("180 × 19 × 0,000365", src)
        self.assertIn("36 / 11 ≈ 3,3", src)


if __name__ == "__main__":
    unittest.main()
