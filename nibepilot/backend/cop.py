"""COP (coefficient of performance) for exhaust air pumps, display only.

Two measures, both from the pump's own registers (F730/F750 via NibeGW,
register list yozik04/nibe f730_f750.json):

1. Instant COP from the air side. The heat taken from the exhaust air is
   airflow (40050, m3/h) x air temperature drop (BT20 40025 - BT21 40026)
   x AIR_KW_PER_M3H_K. The heat delivered is that plus the compressor's
   electrical input (43141, kW), so COP = (air heat + input) / input.
   The constant is the one from the user's own Home Assistant helper.
   The heat in water vapour that condenses in the evaporator is not seen,
   so the value is rough. It means nothing during a defrost or just after
   the compressor starts, so it is hidden or marked then.

2. Energy COP from cumulative counters over a period: heat delivered by
   the compressor (44308 heating, 44306 hot water) divided by the
   compressor's electricity (43144 total, 43305 hot water). Heating
   electricity is total minus hot water. Fans, circulation pumps and the
   immersion heater are not in the electricity counters, so this is the
   compressor's COP, somewhat higher than the whole system's.

3. The air-side COP over a period (fork 1.9.41.2): the air heat and the
   compressor input are integrated per sample into hourly sums, and a
   period's COP is (air heat + electricity) / electricity, so it can be
   compared bar by bar with the energy COP.

Nothing here ever steers the pump.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

# kW per (m3/h x K). Dry air at 20 °C gives about 0.000335
# (1.2 kg/m3 x 1.005 kJ/kgK / 3600); this value is about 9 % higher.
AIR_KW_PER_M3H_K = 0.000365

# Below this compressor input (kW) the compressor is treated as stopped.
MIN_COMPRESSOR_KW = 0.1

# The instant value is marked unsettled this long after a compressor start.
SETTLE_SECONDS = 10 * 60

# A period needs at least this much compressor electricity (kWh) for a COP.
MIN_ELEC_KWH = 0.05

# Counter keys (kWh) and their columns in the history database.
COP_COUNTER_COLUMNS: Dict[str, str] = {
    "heat_energy_cpr": "heat_cpr",
    "heat_energy_hw_cpr": "heat_hw",
    "compressor_energy_total": "elec_total",
    "compressor_energy_hw": "elec_hw",
}
ENERGY_COUNTER_KEYS = frozenset(COP_COUNTER_COLUMNS)


def _num(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if out == out else None


def instant_air_cop(tel: Dict[str, Any]) -> Optional[float]:
    """Instant COP from the air side, or None when it cannot be computed:
    an input is missing, the compressor is stopped, a defrost is running,
    or the air is not cooled (then the formula says nothing useful)."""
    if tel.get("defrosting") is True:
        return None
    power = _num(tel.get("compressor_power"))
    flow = _num(tel.get("air_flow"))
    t_in = _num(tel.get("exhaust_temp"))
    t_out = _num(tel.get("extract_temp"))
    if power is None or flow is None or t_in is None or t_out is None:
        return None
    if power < MIN_COMPRESSOR_KW or flow <= 0.0:
        return None
    air_kw = (t_in - t_out) * flow * AIR_KW_PER_M3H_K
    if air_kw <= 0.0:
        return None
    return round((air_kw + power) / power, 2)


AIR_COP_INPUT_KEYS = ("compressor_power", "air_flow", "exhaust_temp", "extract_temp")

# Longest gap (s) between two samples that is still integrated. A longer
# gap (NibePilot stopped, HA unreachable) adds nothing rather than guess.
AIR_MAX_STEP_SECONDS = 600.0


def air_side_power(tel: Dict[str, Any]) -> Optional[Tuple[float, float]]:
    """(heat taken from the air in kW, compressor input in kW) for the
    air-side COP over time, or None when an input is missing.

    A stopped compressor gives (0, 0). During a defrost, or when the air
    is not cooled, the air heat counts as 0 while the electricity still
    counts, so the period's COP includes what a defrost costs, as the
    pump's own counters do."""
    power = _num(tel.get("compressor_power"))
    flow = _num(tel.get("air_flow"))
    t_in = _num(tel.get("exhaust_temp"))
    t_out = _num(tel.get("extract_temp"))
    if power is None or flow is None or t_in is None or t_out is None:
        return None
    if power < MIN_COMPRESSOR_KW:
        return (0.0, 0.0)
    if tel.get("defrosting") is True or flow <= 0.0:
        return (0.0, power)
    return (max(0.0, (t_in - t_out) * flow * AIR_KW_PER_M3H_K), power)


def air_cop_mapped(config: Optional[Dict[str, Any]]) -> bool:
    """True when the four inputs of the air-side COP are mapped."""
    ent = (config or {}).get("entities") or {}
    return all(str(ent.get(key) or "").strip() for key in AIR_COP_INPUT_KEYS)


def air_period(air_kwh: Optional[float], elec_kwh: Optional[float]) -> Dict[str, Any]:
    """Air-side COP for a period from summed energy: (air heat + el) / el."""
    heat = (air_kwh + elec_kwh) if (air_kwh is not None and elec_kwh is not None) else None
    return {
        "cop": cop_ratio(heat, elec_kwh),
        "heat_kwh": round(heat, 2) if heat is not None else None,
        "elec_kwh": round(elec_kwh, 2) if elec_kwh is not None else None,
    }


def cop_ratio(heat_kwh: Optional[float], elec_kwh: Optional[float]) -> Optional[float]:
    """heat / electricity, or None when either is missing or the
    electricity is too small to divide by."""
    if heat_kwh is None or elec_kwh is None or elec_kwh < MIN_ELEC_KWH or heat_kwh < 0.0:
        return None
    return round(heat_kwh / elec_kwh, 2)


def split_cop(deltas: Dict[str, Optional[float]]) -> Dict[str, Any]:
    """COP for heating, hot water and both, from counter deltas (kWh)
    keyed by the history columns (heat_cpr, heat_hw, elec_total, elec_hw).

    Heating electricity is elec_total minus elec_hw. A part whose counters
    are missing gets None, never 0.
    """
    heat_cpr = deltas.get("heat_cpr")
    heat_hw = deltas.get("heat_hw")
    elec_total = deltas.get("elec_total")
    elec_hw = deltas.get("elec_hw")
    elec_heat = (
        max(0.0, elec_total - elec_hw) if (elec_total is not None and elec_hw is not None) else None
    )
    heat_total = heat_cpr + heat_hw if (heat_cpr is not None and heat_hw is not None) else None

    def part(heat: Optional[float], elec: Optional[float]) -> Dict[str, Any]:
        return {
            "cop": cop_ratio(heat, elec),
            "heat_kwh": round(heat, 1) if heat is not None else None,
            "elec_kwh": round(elec, 1) if elec is not None else None,
        }

    total = part(heat_total, elec_total)
    return {
        **total,
        "heating": part(heat_cpr, elec_heat),
        "hot_water": part(heat_hw, elec_hw),
    }


def counters_mapped(config: Optional[Dict[str, Any]]) -> bool:
    """True when all four counters for the energy COP are mapped: heat
    (44308, 44306) and compressor electricity (43144, 43305). Heating
    and hot water cannot be told apart without all of them."""
    ent = (config or {}).get("entities") or {}
    return all(str(ent.get(key) or "").strip() for key in COP_COUNTER_COLUMNS)


class InstantCopTracker:
    """Keeps when the compressor last started, so the instant COP can be
    marked unsettled for SETTLE_SECONDS after a start (and after a
    NibePilot restart, when the start time is unknown)."""

    def __init__(self) -> None:
        self._on_since: Optional[float] = None

    def update(self, tel: Dict[str, Any], now: float) -> Dict[str, Any]:
        power = _num(tel.get("compressor_power"))
        freq = _num(tel.get("compressor_freq")) or 0.0
        running = (power is not None and power >= MIN_COMPRESSOR_KW) or freq > 5.0
        if running:
            if self._on_since is None:
                self._on_since = now
        else:
            self._on_since = None
        value = instant_air_cop(tel)
        settling = bool(
            value is not None and self._on_since is not None and now - self._on_since < SETTLE_SECONDS
        )
        return {"cop_instant_air": value, "cop_instant_settling": settling}
