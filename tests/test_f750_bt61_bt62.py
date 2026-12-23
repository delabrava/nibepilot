"""Nibe F750 over NibeGW: supply/return lines are 40047 (BT61) / 40048 (BT62).

On an F750 the BT2 (40008) and BT3 (40012) entities do not show the real
supply and return line temperatures; 40047 and 40048 do. These tests cover:

- validation: 40047/40048 pass the NibeGW profile check for
  supply_temp_s1/return_temp, so a manual mapping is not dropped as
  "unverified" at runtime; 40008/40012 still pass; the two are not swapped,
- discovery: with model F750 they are chosen even when 40008/40012 exist
  (and despite the BT61/BT62 exclusion for supply_temp_s1); other F-series
  models still get 40008/40012,
- UI catalog: the F750 hints and labels reach the client, and the model
  tables stay in step with the discovery overrides.
"""

from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path

PROJECT_APP_DIR = Path(__file__).resolve().parent.parent / "nibepilot"
sys.path.insert(0, str(PROJECT_APP_DIR))

from backend.entity_specs import (  # noqa: E402
    resolve_mapping_profile,
    validate_entity_for_profile,
)
from backend.ha_client import HomeAssistantClient  # noqa: E402
from backend.ha_common import _MODEL_DISCOVERY_OVERRIDES  # noqa: E402
from backend.pump_models import (  # noqa: E402
    MODEL_ENTITY_LABELS,
    MODEL_REGISTER_HINTS,
    export_catalog_for_client,
)

BT61 = "sensor.bt61_supply_radiator_temp_40047"
BT62 = "sensor.bt62_return_radiator_temp_40048"
BT2 = "sensor.bt2_supply_temp_s1_40008"
BT3 = "sensor.eb100_ep14_bt3_return_temp_40012"


def _ent(eid, name, state):
    return {"entity_id": eid, "domain": "sensor", "friendly_name": name,
            "state": state, "unit": "°C", "attributes": {}}


def _f750_entities():
    """F750 over NibeGW: both the BT2/BT3 and the BT61/BT62 sensors exist."""
    return [
        _ent("sensor.bt1_outdoor_temperature_40004", "BT1 Outdoor Temperature", "-2.0"),
        _ent(BT2, "BT2 Supply temp S1", "20.1"),
        _ent(BT3, "EB100-EP14-BT3 Return temp", "20.0"),
        _ent(BT61, "BT61 Supply Radiator Temp", "34.5"),
        _ent(BT62, "BT62 Return Radiator Temp", "29.8"),
        _ent("sensor.bt7_hw_top_40013", "BT7 HW Top", "50.0"),
        _ent("sensor.bt6_hw_load_40014", "BT6 HW Load", "47.0"),
        _ent("sensor.calc_supply_s1_43009", "Calc. Supply S1", "35.0"),
    ]


def _nibegw_profile(model_id):
    return resolve_mapping_profile({
        "pump_profile": {
            "connection_type": "nibegw",
            "pump_series": "f_series",
            "model_id": model_id,
            "climate_systems": 1,
        }
    })


def _discover(entities, model_id):
    ha = HomeAssistantClient()

    async def _fake_list():
        return entities

    ha.list_entities = _fake_list  # type: ignore[method-assign]
    return asyncio.run(ha.auto_discover(
        connection_type="nibegw", pump_series="f_series", model_id=model_id))


class TestF750Validation(unittest.TestCase):
    def test_40047_40048_pass_nibegw_validation(self):
        prof = _nibegw_profile("f750")
        ok_s, why_s = validate_entity_for_profile("supply_temp_s1", BT61, prof)
        ok_r, why_r = validate_entity_for_profile("return_temp", BT62, prof)
        self.assertTrue(ok_s, why_s)
        self.assertTrue(ok_r, why_r)

    def test_40008_40012_still_valid(self):
        prof = _nibegw_profile("f1245")
        self.assertTrue(validate_entity_for_profile("supply_temp_s1", BT2, prof)[0])
        self.assertTrue(validate_entity_for_profile("return_temp", BT3, prof)[0])

    def test_swapped_registers_rejected(self):
        """40048 is a return sensor and must not pass as supply, and vice versa."""
        prof = _nibegw_profile("f750")
        self.assertFalse(validate_entity_for_profile("supply_temp_s1", BT62, prof)[0])
        self.assertFalse(validate_entity_for_profile("return_temp", BT61, prof)[0])


class TestF750Discovery(unittest.TestCase):
    def test_f750_discovery_prefers_bt61_bt62(self):
        m = _discover(_f750_entities(), "f750")["matched_entities"]
        self.assertEqual(m.get("supply_temp_s1"), BT61)
        self.assertEqual(m.get("return_temp"), BT62)

    def test_other_f_models_keep_bt2_bt3(self):
        for model in ("f730", "f1245"):
            with self.subTest(model=model):
                m = _discover(_f750_entities(), model)["matched_entities"]
                self.assertEqual(m.get("supply_temp_s1"), BT2)
                self.assertEqual(m.get("return_temp"), BT3)

    def test_f750_without_bt61_bt62_falls_back_to_bt2_bt3(self):
        ents = [e for e in _f750_entities() if e["entity_id"] not in (BT61, BT62)]
        m = _discover(ents, "f750")["matched_entities"]
        self.assertEqual(m.get("supply_temp_s1"), BT2)
        self.assertEqual(m.get("return_temp"), BT3)

    def test_bt61_exclusion_still_applies_to_other_models(self):
        """Only the F750 override may pick BT61; without BT2 another model maps no BT61."""
        ents = [e for e in _f750_entities() if e["entity_id"] != BT2]
        m = _discover(ents, "f730")["matched_entities"]
        self.assertNotEqual(m.get("supply_temp_s1"), BT61)


class TestF750UiCatalog(unittest.TestCase):
    def test_catalog_carries_f750_hints_and_labels(self):
        cat = export_catalog_for_client()
        hints = cat["model_registers"]["f750"]["nibegw"]
        labels = cat["model_labels"]["f750"]["nibegw"]
        self.assertEqual(hints["supply_temp_s1"], "40047")
        self.assertEqual(hints["return_temp"], "40048")
        self.assertEqual(labels["supply_temp_s1"]["sv"], "BT61 Framledning S1")
        self.assertEqual(labels["return_temp"]["sv"], "BT62 Returledning")
        self.assertEqual(labels["sch_supply"]["sv"], "Fram (BT61)")
        self.assertEqual(labels["sch_return"]["sv"], "Retur (BT62)")
        for entry in labels.values():
            self.assertTrue(entry.get("sv") and entry.get("en"), entry)

    def test_default_hints_unchanged(self):
        cat = export_catalog_for_client()
        self.assertEqual(cat["registers"]["nibegw"]["supply_temp_s1"], "40008")
        self.assertEqual(cat["registers"]["nibegw"]["return_temp"], "40012")

    def test_model_tables_in_step_with_discovery_overrides(self):
        """Every model/connection/key with a discovery override has a UI hint, and vice versa."""
        def keys(table):
            return {(m, c, k) for m, conns in table.items() for c, ks in conns.items() for k in ks}
        # VVM S GP1 (upstream 1.9.50): discovery pattern is in ha_discovery.py.
        upstream_only = {"f2050_vvm_s", "s2125_vvm_s"}
        hints = {m: c for m, c in MODEL_REGISTER_HINTS.items() if m not in upstream_only}
        self.assertEqual(keys(hints), keys(_MODEL_DISCOVERY_OVERRIDES))
        for model, conns in hints.items():
            for conn, ks in conns.items():
                for key, reg in ks.items():
                    with self.subTest(model=model, key=key):
                        self.assertIn(reg, _MODEL_DISCOVERY_OVERRIDES[model][conn][key][0])
                        self.assertIn(key, MODEL_ENTITY_LABELS[model][conn])


if __name__ == "__main__":
    unittest.main()
