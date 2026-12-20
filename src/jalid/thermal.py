"""Passive cold-box thermal model.

A vaccine carrier with conditioned ice packs holds ~4C while ice lasts, then
warms toward ambient following Newton's law of cooling. Damage is accumulated
as degree-hours above 8C (the upper 2-8C storage limit), in the spirit of
vaccine vial monitors (VVM): a lot is discarded when its accumulated
degree-hours exceed its thermal budget. Mean kinetic temperature (Haynes,
1971) is provided for reporting.

All parameters are explicit and configurable; defaults are modeled values,
disclosed in docs/operations-and-safety.md, not measured from a specific box.
"""
from __future__ import annotations

import math

ICE_HOLD_HOURS = 6.0   # last-mile carrier, opened at stops (modeled)      # hours near 4C while ice packs last (modeled)
BOX_START_C = 4.0
LIMIT_C = 8.0


def box_temperature(hours_since_pack: float, ambient_c: float, k: float) -> float:
    """Box temperature after `hours_since_pack` at constant ambient."""
    if hours_since_pack <= ICE_HOLD_HOURS:
        return BOX_START_C
    t = hours_since_pack - ICE_HOLD_HOURS
    return ambient_c - (ambient_c - BOX_START_C) * math.exp(-k * t)


def degree_hours(arrival_hour: float, depart_hour: float,
                 ambient_at, k: float, step: float = 0.5,
                 cap: float | None = None) -> float:
    """Integrate max(0, T_box - 8C) from packing (departure) to arrival.

    ambient_at(hour_of_day) -> ambient temperature C (forecast or realised).
    """
    total = 0.0
    t = depart_hour
    while t < arrival_hour:
        h = min(step, arrival_hour - t)
        mid = t + h / 2
        tb = box_temperature(mid - depart_hour, ambient_at(mid % 24), k)
        total += max(0.0, tb - LIMIT_C) * h
        if cap is not None and total > cap:
            return total
        t += h
    return total


def survives(arrival_hour: float, depart_hour: float, ambient_at,
             k: float, thermal_budget: float) -> bool:
    return degree_hours(arrival_hour, depart_hour, ambient_at, k,
                        cap=thermal_budget) <= thermal_budget


def mean_kinetic_temperature(temps_c: list[float], dh_kj_mol: float = 83.144) -> float:
    """Haynes mean kinetic temperature (C) of a temperature series."""
    if not temps_c:
        raise ValueError("empty series")
    r = 0.008314462618  # kJ/mol/K
    vals = [math.exp(-dh_kj_mol / (r * (t + 273.15))) for t in temps_c]
    mkt_k = (-dh_kj_mol / r) / math.log(sum(vals) / len(vals))
    return mkt_k - 273.15
