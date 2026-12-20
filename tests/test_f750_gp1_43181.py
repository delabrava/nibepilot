"""Nibe F750 over NibeGW: the circulation pump GP1 is register 43181.

On an F730/F750 the only circulation pump (GP1) is reported as 43181
"Chargepump speed" (yozik04/nibe f730_f750.json). 43437 "Supply Pump Speed
EP14" also exists there but is not the F750 pump. These tests cover:

- validation: 43181 passes the NibeGW profile check for supply_pump_speed,
  so a manual mapping is no longer rejected; 43437 still passes,
- discovery: with model F750, 43181 is chosen even when 43437 exists; other
  models keep 43437; an F750 without 43181 falls back to 43437,
- UI catalog: the F750 hint and label reach the client.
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
from backend.pump_models import export_catalog_for_client  # noqa: E402

GP1_43181 = "sensor.chargepump_speed_43181"
EP14_43437 = "sensor.supply_pump_speed_ep14_43437"


def _ent(eid, name, state, unit="%"):
    return {"entity_id": eid, "domain": "sensor", "friendly_name": name,
            "state": state, "unit": unit, "attributes": {}}


def _f750_entities():
    return [
        _ent("sensor.bt1_outdoor_temperature_40004", "BT1 Outdoor Temperature", "-2.0", "°C"),
        _ent(EP14_43437, "Supply Pump Speed EP14", "0"),
        _ent(GP1_43181, "Chargepump speed", "45"),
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


class TestF750Gp1Validation(unittest.TestCase):
    def test_43181_passes_nibegw_validation(self):
        ok, why = validate_entity_for_profile("supply_pump_speed", GP1_43181, _nibegw_profile("f750"))
        self.assertTrue(ok, why)

    def test_43437_still_valid(self):
        for model in ("f750", "f1245"):
            with self.subTest(model=model):
                ok, why = validate_entity_for_profile("supply_pump_speed", EP14_43437, _nibegw_profile(model))
                self.assertTrue(ok, why)

    def test_43181_not_a_brine_pump(self):
        self.assertFalse(validate_entity_for_profile(
            "brine_pump_speed", GP1_43181, _nibegw_profile("f750"))[0])


class TestF750Gp1Discovery(unittest.TestCase):
    def test_f750_prefers_43181(self):
        m = _discover(_f750_entities(), "f750")["matched_entities"]
        self.assertEqual(m.get("supply_pump_speed"), GP1_43181)

    def test_other_models_keep_43437(self):
        for model in ("f1245",):  # upstream 1.9.38 (#61) moved F730 to 43181 too
            with self.subTest(model=model):
                m = _discover(_f750_entities(), model)["matched_entities"]
                self.assertEqual(m.get("supply_pump_speed"), EP14_43437)

    def test_f750_without_43181_falls_back_to_43437(self):
        ents = [e for e in _f750_entities() if e["entity_id"] != GP1_43181]
        m = _discover(ents, "f750")["matched_entities"]
        self.assertEqual(m.get("supply_pump_speed"), EP14_43437)


class TestF750Gp1UiCatalog(unittest.TestCase):
    def test_catalog_carries_gp1_hint_and_label(self):
        cat = export_catalog_for_client()
        self.assertEqual(cat["model_registers"]["f750"]["nibegw"]["supply_pump_speed"], "43181")
        label = cat["model_labels"]["f750"]["nibegw"]["supply_pump_speed"]
        self.assertEqual(label["sv"], "GP1 Cirkulationspump %")
        self.assertTrue(label["en"])

    def test_default_hint_unchanged(self):
        cat = export_catalog_for_client()
        self.assertEqual(cat["registers"]["nibegw"]["supply_pump_speed"], "43437")


if __name__ == "__main__":
    unittest.main()
