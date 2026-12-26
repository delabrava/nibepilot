"""Fork 1.9.41.6: advisory setpoint for an air-air heat pump (step 2).

The air-air heat pump leads in mild weather and the F750 is trim and
backup. NibePilot suggests the setpoint it would give the air-air pump,
from the same indoor sensor (BT50) and target as the F750 control, and
logs the suggestion. Nothing is written to the air-air pump.

Rule (from Erik's data, Dec 2026): the room ends up about 2-2.5 °C above
the setpoint, so in mild weather the target lies between 18 and 19.
Instead of an on/off thermostat between 18 and 20 the suggestion moves
one step at a time:

* 15 min mean of BT50 at least ``band_c`` below target -> one step up,
  at least ``band_c`` above -> one step down, otherwise unchanged.
* At most one step per ``hold_min`` minutes.
* During quiet hours (quiet fan gives less heat) the suggestion is
  ``quiet_step_c`` higher than the base value.
* When the F750 runs its immersion heater and it is below target, one
  step up without waiting for the hold time (air-air is cheaper).
* Clamped to min/max from the config and from the climate entity, in the
  entity's own step size (target_temp_step, default 1 °C).
* Never more than one step away from the unit's actual setpoint, so the
  advice does not wind up while an HA automation still sets the unit.
"""

from __future__ import annotations

import math
import time
from collections import deque
from typing import Any, Deque, Dict, Optional, Tuple

MEAN_WINDOW_SEC = 15 * 60
MIN_MEAN_SAMPLES = 5


def _num(v: Any) -> Optional[float]:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


class AirAirAdvisor:
    _heater_stepped: bool = False
    _last_quiet: Optional[bool] = None
    _last_actual: Optional[float] = None

    def __init__(self) -> None:
        self._samples: Deque[Tuple[float, float]] = deque()
        self.base: Optional[float] = None
        self.last_change_ts: float = 0.0
        self.last_suggested: Optional[float] = None

    def reset(self) -> None:
        self._samples.clear()
        self.base = None
        self.last_change_ts = 0.0
        self.last_suggested = None
        self._heater_stepped = False
        self._last_quiet = None
        self._last_actual = None

    def _mean(self, now: float, indoor: Optional[float]) -> Optional[float]:
        if indoor is not None:
            self._samples.append((now, indoor))
        while self._samples and self._samples[0][0] < now - MEAN_WINDOW_SEC:
            self._samples.popleft()
        if len(self._samples) < MIN_MEAN_SAMPLES:
            return None
        return sum(v for _, v in self._samples) / len(self._samples)

    def evaluate(
        self,
        tel: Dict[str, Any],
        config: Dict[str, Any],
        now: Optional[float] = None,
        target: Optional[float] = None,
    ) -> Dict[str, Any]:
        """``target``: the effective indoor target of the F750 control (HA
        target entity, away drop), falls back to indoor.target_s1."""
        now = time.time() if now is None else float(now)
        cfg = config.get("air_air") or {}
        ents = config.get("entities") or {}
        out: Dict[str, Any] = {"enabled": False, "suggested_setpoint": None}
        if not str(ents.get("air_air_climate") or "").strip() or not cfg.get("advice_enabled", True):
            self.reset()
            return out
        if tel.get("aa_mode") is None:
            # Unit unavailable: keep the state, suggest nothing this cycle.
            return out

        target = _num(target) or _num((config.get("indoor") or {}).get("target_s1")) or 21.0
        band = _num(cfg.get("band_c")) or 0.15
        hold_sec = max(60.0, (_num(cfg.get("hold_min")) or 30.0) * 60.0)
        step = _num(tel.get("aa_step")) or 1.0
        if step <= 0:
            step = 1.0
        lo = _num(cfg.get("min_setpoint_c")) or 18.0
        hi = _num(cfg.get("max_setpoint_c")) or 21.0
        ent_lo, ent_hi = _num(tel.get("aa_min")), _num(tel.get("aa_max"))
        if ent_lo is not None:
            lo = max(lo, ent_lo)
        if ent_hi is not None:
            hi = min(hi, ent_hi)
        if hi < lo:
            hi = lo
        quiet_add = (_num(cfg.get("quiet_step_c")) or 0.0) if tel.get("aa_quiet") is True else 0.0

        def snap(v: float) -> float:
            return round(round(v / step) * step, 2)

        def clamp(v: float) -> float:
            return min(hi, max(lo, snap(v)))

        if self.base is None:
            start = _num(cfg.get("start_setpoint_c")) or 19.0
            self.base = clamp(start)
            self.last_change_ts = now

        # Anti-windup: the base stays within one step of what the unit is
        # actually set to (minus the quiet-hours step). While someone else
        # (an HA automation) sets the unit, the suggestion is thus always
        # "the next move from now", never a value that drifted to max/min.
        # Once NibePilot sets the unit itself (step 3) the two are equal
        # and the limit never binds.
        actual = _num(tel.get("aa_setpoint"))
        up_lim, down_lim = hi - quiet_add, lo - quiet_add
        if actual is not None:
            if self._last_actual is not None and actual != self._last_actual and actual != self.last_suggested:
                # Someone else changed the unit: give it the hold time to respond.
                self.last_change_ts = now
            self._last_actual = actual
            ref = actual - quiet_add
            self.base = min(ref + step, max(ref - step, self.base))
            up_lim, down_lim = min(up_lim, ref + step), max(down_lim, ref - step)
        can_up = self.base + 1e-6 < up_lim
        can_down = self.base - 1e-6 > down_lim

        mean = self._mean(now, _num(tel.get("indoor_temp_s1")))
        reason = "hold"
        if mean is not None:
            dev = mean - target
            heater_on = (_num(tel.get("heater_power")) or 0.0) > 0.1
            waited = now - self.last_change_ts >= hold_sec
            if not heater_on:
                self._heater_stepped = False
            if (
                heater_on and dev < 0 and cfg.get("heater_boost_enabled", True)
                and can_up and (waited or not self._heater_stepped)
            ):
                # One immediate step per heater episode; further steps wait
                # for the hold time as usual.
                self.base = clamp(self.base + step)
                self.last_change_ts = now
                self._heater_stepped = True
                reason = "heater"
            elif waited and dev <= -band and can_up:
                self.base = clamp(self.base + step)
                self.last_change_ts = now
                reason = "cold"
            elif waited and dev >= band and can_down:
                self.base = clamp(self.base - step)
                self.last_change_ts = now
                reason = "warm"
            elif not waited:
                reason = "wait"
        else:
            reason = "no_mean"

        suggested = clamp(self.base + quiet_add)
        quiet_now = tel.get("aa_quiet") is True
        quiet_edge = self._last_quiet is not None and quiet_now != self._last_quiet
        self._last_quiet = quiet_now
        moved = self.last_suggested is not None and suggested != self.last_suggested
        if moved and reason in ("hold", "wait", "no_mean") and quiet_edge:
            reason = "quiet"
        # Only the rule's own moves are logged; a move that only follows the
        # unit's actual setpoint (anti-windup above) is not a new suggestion.
        changed = moved and reason in ("cold", "warm", "heater", "quiet")
        prev = self.last_suggested
        self.last_suggested = suggested
        next_in = max(0.0, hold_sec - (now - self.last_change_ts)) / 60.0
        return {
            "enabled": True,
            "suggested_setpoint": suggested,
            "previous_setpoint": prev,
            "changed": changed,
            "reason": reason,
            "mean_15min": None if mean is None else round(mean, 2),
            "target": target,
            "band_c": band,
            "quiet": tel.get("aa_quiet") is True,
            "next_change_min": round(next_in),
            "min_setpoint": lo,
            "max_setpoint": hi,
            "step": step,
        }


_REASON_SV = {
    "cold": "för kallt",
    "warm": "för varmt",
    "heater": "F750 kör elpatron",
    "quiet": "tysta timmar",
}
_REASON_EN = {
    "cold": "too cold",
    "warm": "too warm",
    "heater": "F750 immersion heater on",
    "quiet": "quiet hours",
}


def advice_log_texts(res: Dict[str, Any]) -> Tuple[str, str]:
    """Decision-log texts for a changed suggestion."""
    prev = res.get("previous_setpoint")
    new = res.get("suggested_setpoint")
    reason = res.get("reason")
    if reason not in _REASON_SV:
        reason = "quiet"
    mean = res.get("mean_15min")
    target = res.get("target")
    prev_txt = "—" if prev is None else f"{float(prev):g}"
    tail_sv = f"medel {mean:.2f} °C, mål {float(target):.1f} °C" if mean is not None else f"mål {float(target):.1f} °C"
    tail_en = f"mean {mean:.2f} °C, target {float(target):.1f} °C" if mean is not None else f"target {float(target):.1f} °C"
    return (
        f"Förslag luft-luft: börvärde {prev_txt} → {float(new):g} °C ({_REASON_SV[reason]}, {tail_sv}).",
        f"Air-air suggestion: setpoint {prev_txt} → {float(new):g} °C ({_REASON_EN[reason]}, {tail_en}).",
    )
