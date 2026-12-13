"""Settings export (GET /api/config/export) and import (POST /api/config/import).

Unit tests cover build_config_export() and prepare_config_import(): the
file types the import accepts and its safety rules (always Simulation,
the stored Tibber token is kept, the pump backup is never replaced, a
rounded position is flagged, unknown keys are dropped). Route tests run
a real NibePilotApp in demo mode: export -> import round trip, error codes,
and that a rejected import changes nothing. The UI part (developer
options card) has no JavaScript test harness in this project.
"""

from __future__ import annotations

import asyncio
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_APP_DIR = Path(__file__).resolve().parent.parent / "nibepilot"
sys.path.insert(0, str(PROJECT_APP_DIR))

from backend.config_store import DEFAULT_CONFIG  # noqa: E402
from backend.main import (  # noqa: E402
    CONFIG_EXPORT_FORMAT,
    TOKEN_MASK,
    ConfigImportError,
    NibePilotApp,
    build_config_export,
    prepare_config_import,
    route_request,
)

SNAPSHOT_A = {"captured_at": "2026-12-01T10:00:00", "curve_offset_s1": -1}
SNAPSHOT_B = {"captured_at": "2026-12-10T08:00:00", "curve_offset_s1": 0}


def _cfg(**overrides):
    """A full config like the one the store holds, with a few changes."""
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    cfg["pump_profile"]["model_id"] = "f750"
    cfg["pump_profile"]["connection_type"] = "nibegw"
    cfg["location"]["latitude"] = 59.123456
    cfg["location"]["longitude"] = 17.654321
    cfg["pump_settings"]["heat_curve_s1"] = 6
    cfg["entities"]["supply_temp_s1"] = "sensor.bt61_supply_radiator_temp_40047"
    for path, val in overrides.items():
        node = cfg
        keys = path.split("__")
        for k in keys[:-1]:
            node = node[k]
        node[keys[-1]] = val
    return cfg


def _export_file(cfg):
    return build_config_export(cfg)


def _diagnostics_file(cfg):
    """Shape of GET /api/diagnostics.json: config with a rounded position."""
    diag_cfg = copy.deepcopy(cfg)
    diag_cfg["location"]["latitude"] = round(diag_cfg["location"]["latitude"], 0)
    diag_cfg["location"]["longitude"] = round(diag_cfg["location"]["longitude"], 0)
    return {"generated_at": "2026-12-12T20:00:00+0100", "mapping_profile": {}, "config": diag_cfg,
            "telemetry": {}, "logs": []}


class TestConfigExport(unittest.TestCase):
    def test_export_has_header_and_whole_config(self):
        cfg = _cfg()
        exp = build_config_export(cfg)
        self.assertEqual(exp["nibepilot_export"]["kind"], "config")
        self.assertEqual(exp["nibepilot_export"]["format"], CONFIG_EXPORT_FORMAT)
        self.assertTrue(exp["nibepilot_export"]["exported_at"])
        self.assertEqual(set(exp["config"]), set(cfg))

    def test_export_leaves_out_tibber_token_and_keeps_exact_position(self):
        cfg = _cfg(price__tibber_api_token="SECRET-TOKEN")
        exp = build_config_export(cfg)
        self.assertNotIn("tibber_api_token", exp["config"]["price"])
        self.assertNotIn("SECRET-TOKEN", json.dumps(exp))
        self.assertEqual(exp["config"]["location"]["latitude"], 59.123456)
        self.assertEqual(exp["config"]["location"]["longitude"], 17.654321)

    def test_export_does_not_change_the_stored_config(self):
        cfg = _cfg(price__tibber_api_token="SECRET-TOKEN")
        before = copy.deepcopy(cfg)
        build_config_export(cfg)
        self.assertEqual(cfg, before)


class TestPrepareConfigImport(unittest.TestCase):
    def test_accepts_export_diagnostics_and_bare_config(self):
        cfg = _cfg()
        for payload, source in (
            (_export_file(cfg), "export"),
            (_diagnostics_file(cfg), "diagnostics"),
            (copy.deepcopy(cfg), "config"),
        ):
            with self.subTest(source=source):
                patch, summary = prepare_config_import(payload, _cfg())
                self.assertEqual(summary["source"], source)
                self.assertEqual(patch["pump_profile"]["model_id"], "f750")
                self.assertEqual(patch["entities"]["supply_temp_s1"], "sensor.bt61_supply_radiator_temp_40047")

    def test_operation_mode_is_always_simulation(self):
        patch, summary = prepare_config_import(_export_file(_cfg(operation_mode="active")), _cfg())
        self.assertEqual(patch["operation_mode"], "simulation")
        self.assertIn("mode_set_simulation", summary["notes"])

        patch, summary = prepare_config_import(_export_file(_cfg(operation_mode="simulation")), _cfg())
        self.assertEqual(patch["operation_mode"], "simulation")
        self.assertNotIn("mode_set_simulation", summary["notes"])

    def test_missing_empty_or_masked_token_keeps_the_stored_one(self):
        current = _cfg(price__tibber_api_token="MY-OWN-TOKEN")
        for token in (None, "", TOKEN_MASK):
            with self.subTest(token=token):
                cfg = _cfg()
                if token is None:
                    cfg["price"].pop("tibber_api_token", None)
                else:
                    cfg["price"]["tibber_api_token"] = token
                patch, summary = prepare_config_import(cfg, current)
                self.assertNotIn("tibber_api_token", patch["price"])
                self.assertIn("tibber_token_kept", summary["notes"])

    def test_no_token_note_when_the_install_has_no_token(self):
        _patch, summary = prepare_config_import(_export_file(_cfg()), _cfg())
        self.assertNotIn("tibber_token_kept", summary["notes"])

    def test_real_token_in_a_bare_config_is_imported(self):
        patch, _summary = prepare_config_import(_cfg(price__tibber_api_token="FILE-TOKEN"), _cfg())
        self.assertEqual(patch["price"]["tibber_api_token"], "FILE-TOKEN")

    def test_pump_backup_imported_only_when_the_install_has_none(self):
        file_cfg = _cfg(pump_backup_snapshot=SNAPSHOT_A)

        patch, summary = prepare_config_import(_export_file(file_cfg), _cfg())
        self.assertEqual(patch["pump_backup_snapshot"], SNAPSHOT_A)
        self.assertIn("backup_imported", summary["notes"])

        patch, summary = prepare_config_import(_export_file(file_cfg), _cfg(pump_backup_snapshot=SNAPSHOT_B))
        self.assertNotIn("pump_backup_snapshot", patch)
        self.assertIn("backup_kept_existing", summary["notes"])

    def test_empty_backup_in_file_never_clears_the_install_backup(self):
        patch, summary = prepare_config_import(_export_file(_cfg()), _cfg(pump_backup_snapshot=SNAPSHOT_B))
        self.assertNotIn("pump_backup_snapshot", patch)
        self.assertNotIn("backup_kept_existing", summary["notes"])

    def test_rounded_position_is_flagged(self):
        _patch, summary = prepare_config_import(_diagnostics_file(_cfg()), _cfg())
        self.assertIn("location_rounded", summary["notes"])

        whole = _cfg(location__latitude=60, location__longitude=18)
        _patch, summary = prepare_config_import(_export_file(whole), _cfg())
        self.assertIn("location_rounded", summary["notes"])

        _patch, summary = prepare_config_import(_export_file(_cfg()), _cfg())
        self.assertNotIn("location_rounded", summary["notes"])

    def test_unknown_keys_are_dropped_and_listed(self):
        exp = _export_file(_cfg())
        exp["config"]["future_feature"] = {"x": 1}
        exp["config"]["price"]["new_option"] = True
        exp["config"]["weekly_report_enabled"] = True
        patch, summary = prepare_config_import(exp, _cfg())
        self.assertNotIn("future_feature", patch)
        self.assertNotIn("new_option", patch["price"])
        self.assertEqual(
            sorted(summary["ignored_keys"]),
            ["future_feature", "price.new_option", "weekly_report_enabled"],
        )

    def test_rejects_files_that_are_not_a_nibepilot_config(self):
        newer = _export_file(_cfg())
        newer["nibepilot_export"]["format"] = CONFIG_EXPORT_FORMAT + 1
        bad_format = _export_file(_cfg())
        bad_format["nibepilot_export"]["format"] = "one"
        other_kind = _export_file(_cfg())
        other_kind["nibepilot_export"]["kind"] = "history"
        cases = {
            "not_object": ["a", "list"],
            "not_nibepilot": {"hello": "world"},
            "newer_format": newer,
            "unknown_format": bad_format,
            "wrong_kind": other_kind,
        }
        for code, payload in cases.items():
            with self.subTest(code=code):
                with self.assertRaises(ConfigImportError) as ctx:
                    prepare_config_import(payload, _cfg())
                self.assertEqual(ctx.exception.code, code)

    def test_does_not_change_the_uploaded_payload(self):
        payload = _export_file(_cfg(operation_mode="active", pump_backup_snapshot=SNAPSHOT_A))
        before = copy.deepcopy(payload)
        prepare_config_import(payload, _cfg(pump_backup_snapshot=SNAPSHOT_B))
        self.assertEqual(payload, before)


def _body(raw: bytes):
    head, body = raw.split(b"\r\n\r\n", 1)
    return head.decode("utf-8"), body


class TestConfigImportExportRoutes(unittest.TestCase):
    def _run(self, coro_fn):
        async def _wrapped():
            with tempfile.TemporaryDirectory() as tmpdir:
                app = NibePilotApp(data_dir=tmpdir)
                await app.initialize()
                await coro_fn(app)
        asyncio.run(_wrapped())

    def test_export_then_import_restores_the_settings(self):
        async def _test(app):
            await route_request(app, "POST", "/api/config", {}, json.dumps({
                "pump_profile": {"model_id": "f750", "connection_type": "nibegw"},
                "location": {"latitude": 59.123456, "longitude": 17.654321},
                "pump_settings": {"heat_curve_s1": 6},
            }).encode())
            saved = app.config_store.get()

            head, body = _body(await route_request(app, "GET", "/api/config/export", {}, b""))
            self.assertIn("200 OK", head)
            self.assertIn('Content-Disposition: attachment; filename="nibepilot_config_', head)
            exported = json.loads(body)

            await route_request(app, "POST", "/api/config/reset", {}, b"{}")
            self.assertNotEqual(app.config_store.get()["pump_profile"]["model_id"], "f750")

            head, body = _body(await route_request(app, "POST", "/api/config/import", {}, json.dumps(exported).encode()))
            self.assertIn("200 OK", head)
            res = json.loads(body)
            self.assertEqual(res["import"]["source"], "export")
            restored = app.config_store.get()
            for section in ("pump_profile", "location", "pump_settings", "entities"):
                self.assertEqual(restored[section], saved[section], section)
            self.assertEqual(restored["operation_mode"], "simulation")
        self._run(_test)

    def test_rejected_import_changes_nothing(self):
        async def _test(app):
            before = copy.deepcopy(app.config_store.get())
            bad_type = _export_file(_cfg())
            bad_type["config"]["pump_settings"]["heat_curve_s1"] = "six"
            cases = {
                "invalid_config": json.dumps(bad_type).encode(),
                "not_json": b'{"config": ',
                "not_nibepilot": b'{"hello": "world"}',
            }
            for code, raw in cases.items():
                with self.subTest(code=code):
                    head, body = _body(await route_request(app, "POST", "/api/config/import", {}, raw))
                    self.assertIn("400", head.splitlines()[0])
                    self.assertEqual(json.loads(body)["error_code"], code)
                    self.assertEqual(app.config_store.get(), before)
        self._run(_test)

    def test_normal_save_still_keeps_masked_token(self):
        """POST /api/config now goes through _save_config_patch; its behaviour is unchanged."""
        async def _test(app):
            await route_request(app, "POST", "/api/config", {}, b'{"price": {"tibber_api_token": "SECRET"}}')
            head, _body_bytes = _body(await route_request(
                app, "POST", "/api/config", {},
                json.dumps({"price": {"tibber_api_token": TOKEN_MASK}, "pump_settings": {"heat_curve_s1": 7}}).encode(),
            ))
            self.assertIn("200 OK", head)
            cfg = app.config_store.get()
            self.assertEqual(cfg["price"]["tibber_api_token"], "SECRET")
            self.assertEqual(cfg["pump_settings"]["heat_curve_s1"], 7)
        self._run(_test)


if __name__ == "__main__":
    unittest.main()
