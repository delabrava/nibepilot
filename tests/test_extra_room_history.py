"""Fork 1.9.56.4: extra room sensors are stored in history.

Extra room sensor 1 and 2 (e.g. a second heating zone) were only read
live. They are now stored in the telemetry table, exported in the 7-day
raw CSV, drawn next to BT50 on the air-air page, and their names can be
edited under the house profile.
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

from backend.history_store import HistoryStore  # noqa: E402
from backend.main import NibePilotApp, route_request  # noqa: E402

FRONTEND = PROJECT_APP_DIR / "frontend"
NODE = shutil.which("node")


class TestHistory(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.hs = HistoryStore(str(Path(self.tmp.name) / "h.db"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_columns_stored(self):
        self.hs.record_sample({"indoor_temp_s1": 20.6, "extra_room_1": 21.3, "extra_room_2": 19.8},
                              {"mode": "active"}, min_interval_sec=0)
        row = self.hs.get_history(hours=1)[-1]
        self.assertEqual(row["extra_room_1"], 21.3)
        self.assertEqual(row["extra_room_2"], 19.8)

    def test_missing_is_null(self):
        self.hs.record_sample({"indoor_temp_s1": 20.6}, {"mode": "active"}, min_interval_sec=0)
        row = self.hs.get_history(hours=1)[-1]
        self.assertIsNone(row["extra_room_1"])
        self.assertIsNone(row["extra_room_2"])

    def test_raw_csv(self):
        self.hs.record_sample({"indoor_temp_s1": 20.6, "extra_room_1": 21.3}, {"mode": "active"}, min_interval_sec=0)
        lines = self.hs.export_telemetry_csv(hours=1).lstrip("\ufeff").splitlines()
        header = lines[0].split(",")
        self.assertIn("extra_room_1", header)
        self.assertIn("extra_room_2", header)
        vals = lines[1].split(",")
        self.assertEqual(vals[header.index("extra_room_1")], "21.3")
        self.assertEqual(vals[header.index("extra_room_2")], "")


class TestLabelSave(unittest.TestCase):
    def test_label_saved_via_config_api(self):
        async def run():
            with tempfile.TemporaryDirectory() as tmp:
                app = NibePilotApp(data_dir=tmp)
                body = json.dumps({"house_profile": {"extra_room_1_label": "Golvvärmedel"}}).encode()
                raw = await route_request(app, "POST", "/api/config", {}, body)
                head = raw.split(b"\r\n\r\n", 1)[0]
                self.assertIn("200", head.decode().split("\r\n")[0])
                self.assertEqual(app.config_store.get()["house_profile"]["extra_room_1_label"], "Golvvärmedel")
                self.assertEqual(app.config_store.get()["house_profile"]["extra_room_2_label"], "Källare / Sovrum")
        asyncio.run(run())


class TestFrontendText(unittest.TestCase):
    def test_label_fields_and_i18n(self):
        forms = (FRONTEND / "js" / "forms.js").read_text(encoding="utf-8")
        self.assertIn('textField("house_profile.extra_room_1_label"', forms)
        self.assertIn('textField("house_profile.extra_room_2_label"', forms)
        self.assertIn('extraRoomEntityLabel("extra_room_1")', forms)
        i18n = (FRONTEND / "i18n.js").read_text(encoding="utf-8")
        for key in ("ent_extra_room_named", "lbl_hp_extra_room_1_label", "lbl_hp_extra_room_2_label"):
            self.assertEqual(i18n.count(f"{key}:"), 2, key)

    def test_chart_draws_extra_rooms(self):
        view = (FRONTEND / "js" / "air_air_view.js").read_text(encoding="utf-8")
        self.assertIn("...roomSeries", view)
        self.assertIn("NP.airAirExtraRooms(state.config)", view)


_HARNESS = r"""
const fs = require("fs");
const vm = require("vm");
const ctx = { window: {}, console };
ctx.window.NibePilot = { state: { lang: process.argv[4] } };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), ctx);
const NP = ctx.window.NibePilot;
process.stdout.write(JSON.stringify(NP.airAirExtraRooms(JSON.parse(process.argv[3]))));
"""


@unittest.skipUnless(NODE, "node not installed")
class TestExtraRoomList(unittest.TestCase):
    def _rooms(self, cfg, lang="sv"):
        harness = Path(tempfile.mkdtemp()) / "er_harness.js"
        harness.write_text(_HARNESS, encoding="utf-8")
        try:
            out = subprocess.run([NODE, str(harness), str(FRONTEND / "js" / "air_air_view.js"), json.dumps(cfg), lang],
                                 capture_output=True, text=True, timeout=30)
        finally:
            shutil.rmtree(harness.parent, ignore_errors=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_only_mapped_rooms_with_own_name(self):
        cfg = {"entities": {"extra_room_1": "sensor.golv", "extra_room_2": ""},
               "house_profile": {"extra_room_1_label": "Golvvärmedel"}}
        self.assertEqual(self._rooms(cfg), [{"key": "extra_room_1", "label": "Golvvärmedel"}])

    def test_default_names(self):
        cfg = {"entities": {"extra_room_1": "sensor.a", "extra_room_2": "sensor.b"},
               "house_profile": {"extra_room_1_label": "Övervåning", "extra_room_2_label": ""}}
        self.assertEqual([r["label"] for r in self._rooms(cfg)], ["Övervåning", "Källare / Sovrum"])
        self.assertEqual([r["label"] for r in self._rooms(cfg, "en")], ["Upstairs", "Basement"])

    def test_none_mapped(self):
        self.assertEqual(self._rooms({"entities": {}}), [])


if __name__ == "__main__":
    unittest.main()
