"""Fork 1.9.56.1: upstream 1.9.42-1.9.56 together with the fork's own features."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "nibepilot"))

from backend.engine.ctl_common import simulated_part  # noqa: E402


class TestFork1956Sync(unittest.TestCase):
    def test_simulated_price_never_reports_a_blocking_ceiling(self):
        out = simulated_part({"offset": 0.0, "indoor_ceiling_blocked": True, "indoor_floor_blocked": True})
        self.assertFalse(out["indoor_ceiling_blocked"])
        self.assertFalse(out["indoor_floor_blocked"])

    def test_pace_selector_is_rendered_once(self):
        """Two inputs for one config path would overwrite each other on save."""
        src = (ROOT / "nibepilot/frontend/js/forms.js").read_text(encoding="utf-8")
        self.assertEqual(src.count('selectField("price.aggressiveness"'), 1)

    def test_import_and_save_share_the_new_backup_steps(self):
        src = (ROOT / "nibepilot/backend/main.py").read_text(encoding="utf-8")
        body = src.split("async def _save_config_patch", 1)[1].split("\nasync def ", 1)[0]
        self.assertIn("_dismiss_foreign_change_notifications", body)
        self.assertIn("_capture_hw_period_backup_if_missing", body)


if __name__ == "__main__":
    unittest.main()
