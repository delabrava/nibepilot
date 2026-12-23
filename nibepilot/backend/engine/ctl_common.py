"""Shared helpers and tables for controller (split out in v1.9.22; behaviour unchanged)."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Any, Dict, Optional

from backend.tz_util import get_tzinfo


HW_MODE_TO_CODE = {
    "blocked": 0,
    "economy": 1,
    "normal": 2,
    "luxury": 3,
}


def _round_step(value: float, step: float) -> float:
    if step <= 0:
        return round(value, 2)
    q = value / step
    steps = math.floor(q + 0.5 + 1e-12) if q >= 0 else -math.floor(-q + 0.5 + 1e-12)
    rounded = steps * step
    if abs(rounded) < 1e-9:
        return 0.0
    return round(rounded, 2)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _measured_degree_minutes(tel: Dict[str, Any]) -> Optional[float]:
    if not tel.get("degree_minutes_is_measured", True):
        return None
    val = tel.get("degree_minutes")
    return float(val) if val is not None else None


def parse_local_return_ts(raw_val: Any, tz_name: Optional[str] = None) -> Optional[float]:
    """Parse an ISO local datetime string (from `<input type='datetime-local'>`) into UTC epoch seconds."""
    text = str(raw_val or "").strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=get_tzinfo(tz_name))
    return dt.timestamp()


def _coerce_room_factor(raw: Any) -> Optional[float]:
    """Room-sensor factor is 0–6. Some integrations publish the raw Modbus value (20 = 2.0)."""
    if raw is None or isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        value = float(raw)
    else:
        text = str(raw).strip().lower()
        if text in ("", "unknown", "unavailable", "none", "null"):
            return None
        try:
            value = float(text.replace(",", "."))
        except ValueError:
            return None
    if math.isnan(value) or math.isinf(value):
        return None
    if value > 6.0:
        value = value / 10.0
    return value


def _room_sensor_use_enabled(raw: Any) -> Optional[bool]:
    """True when the pump setting says the room sensor may control the zone."""
    if raw is None or isinstance(raw, bool):
        return True if raw else (False if raw is False else None)
    text = str(raw).strip().lower()
    if text in ("", "unknown", "unavailable", "none", "null"):
        return None
    try:
        value = float(text.replace(",", "."))
    except ValueError:
        value = None
    if value is not None:
        if value <= 0:
            return False
        if abs(value - 1.0) < 0.01:
            return True
        return None
    if any(word in text for word in ("värme", "varme", "heat")):
        return True
    if text in ("off", "från", "fran", "false", "no", "nej") or "cool" in text or "kyla" in text:
        return False
    if text in ("on", "true", "yes", "ja"):
        return True
    return None


def room_sensor_controls_heating(use_raw: Any, factor: Any) -> bool:
    """The pump's own room sensor will cancel an external curve offset on this zone.

    Use-room-sensor off wins even if a factor is stored. Factor 0 means the sensor
    is connected but does not move the supply temperature.
    """
    use_on = _room_sensor_use_enabled(use_raw)
    fac = _coerce_room_factor(factor)
    if use_on is False:
        return False
    if use_on is True:
        return True if fac is None else fac > 0.05
    return fac is not None and fac > 0.05


# fork 1.9.41.6: modules that can run in simulation only. A simulated module
# is computed and shown, but the pump is controlled exactly as if it were off.
SIMULATABLE_MODULES = ("weather", "price")


def simulated_modules(config: Dict[str, Any]) -> frozenset:
    """Modules that are on, but set to simulation only."""
    out = set()
    for name in SIMULATABLE_MODULES:
        sec = config.get(name)
        if isinstance(sec, dict) and sec.get("enabled") and sec.get("simulate"):
            out.add(name)
    return frozenset(out)


def module_controls(config: Dict[str, Any], name: str) -> bool:
    """True when a module is on and really controls the pump (not simulated)."""
    sec = config.get(name)
    return isinstance(sec, dict) and bool(sec.get("enabled")) and not (
        name in SIMULATABLE_MODULES and bool(sec.get("simulate"))
    )


def control_config(config: Dict[str, Any]) -> Dict[str, Any]:
    """The config the pump is controlled with: simulated modules are off.

    Returns the same object when nothing is simulated. Otherwise a shallow
    copy where only the simulated sections are copied and switched off.
    """
    sims = simulated_modules(config)
    if not sims:
        return config
    out = dict(config)
    for name in sims:
        sec = dict(config[name])
        sec["enabled"] = False
        out[name] = sec
    return out


def simulated_part(sim_res: Dict[str, Any]) -> Dict[str, Any]:
    """A simulated module's result, as shown in the evaluation.

    Everything the module computed is kept for display, with the parts that
    would control the pump moved to sim_* keys. offset is 0 and dm_override
    is None, since that is what really reaches the pump. Other readers of
    the evaluation (HA sensors, the explain log, the safety check) therefore
    see the real control, and only the UI reads the sim_* keys.
    """
    out = dict(sim_res)
    out["simulated"] = True
    out["enabled"] = False
    out["sim_offset"] = float(sim_res.get("offset") or 0.0)
    out["offset"] = 0.0
    if "dm_override" in sim_res:
        out["sim_dm_override"] = sim_res.get("dm_override")
        out["dm_override"] = None
    for key in ("indoor_floor_blocked", "indoor_ceiling_blocked"):
        if key in sim_res:
            out[key] = False
    out["sim_reason_sv"] = str(sim_res.get("reason_sv") or "")
    out["sim_reason_en"] = str(sim_res.get("reason_en") or "")
    out["reason_sv"] = ""
    out["reason_en"] = ""
    return out
