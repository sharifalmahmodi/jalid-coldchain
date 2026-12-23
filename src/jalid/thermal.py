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

    The box temperature follows Newton's law dT/dt = k(T_amb(t) - T) after
    the ice hold, integrated exactly per segment: ambient is sampled at each
    segment midpoint and held constant over the segment, the exponential
    step and the degree-hour integral (including the closed-form 8C
    crossing) are analytic. Segments align to hour boundaries so hourly
    ambient series are integrated exactly. (Before 0.2.0 this applied the
    constant-ambient closed form with the instantaneous ambient, which
    under-counted damage on trips through a hot afternoon into a cool
    evening; see docs/thermal-fidelity.json.)
    """
    t = depart_hour + ICE_HOLD_HOURS
    if arrival_hour <= t:
        return 0.0
    temp, total = BOX_START_C, 0.0
    while t < arrival_hour - 1e-12:
        seg_end = min(arrival_hour, t + step, math.floor(t) + 1.0)
        if seg_end <= t:
            seg_end = min(arrival_hour, t + step)
        amb = ambient_at((t + seg_end) / 2 % 24)
        h = seg_end - t
        end_temp = amb - (amb - temp) * math.exp(-k * h)

        def integ(s0: float, s1: float) -> float:
            return (amb - LIMIT_C) * (s1 - s0) + (amb - temp) / k * (
                math.exp(-k * s1) - math.exp(-k * s0))

        lo, hi = temp - LIMIT_C, end_temp - LIMIT_C
        if lo > 0 and hi > 0:
            total += integ(0.0, h)
        elif lo > 0 or hi > 0:
            ratio = (amb - LIMIT_C) / (amb - temp)
            if 0 < ratio < 1:
                s_star = -math.log(ratio) / k
                total += integ(0.0, s_star) if lo > 0 else integ(s_star, h)
        if cap is not None and total > cap:
            return total
        temp, t = end_temp, seg_end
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
