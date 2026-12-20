"""Dispatch-day episode generation and realised-outcome evaluation.

Real inputs: facility locations/types (OpenStreetMap, ODbL) and hourly ambient
temperature (Open-Meteo archive). Modeled inputs, disclosed wherever results
are reported: demand by facility type, lot supply/expiry mix, fleet, road
factor/speed, closure-delay distribution, cold-box parameters. Episodes are a
simulation benchmark, not field evidence.
"""
from __future__ import annotations

import math
import random
from dataclasses import dataclass

from .domain import Facility, Lot, Plan, Vehicle, haversine_km, road_km
from .routing import leg_hours, route_km
from .domain import SERVICE_MIN
from .thermal import degree_hours

HUBS = {
    "Sanaa": (15.3694, 44.1910), "Ibb": (13.9667, 44.1833),
    "Taiz": (13.5789, 44.0219), "Hodeidah": (14.7979, 42.9545),
    "Aden": (12.7855, 45.0187), "Mukalla": (14.5425, 49.1242),
}
DEMAND_RANGE = {"hospital": (700, 1800), "clinic": (180, 550),
                "pharmacy": (80, 260), "doctors": (60, 180)}


@dataclass
class Episode:
    hub: str
    depot: tuple[float, float]
    facilities: list[Facility]
    lots: list[Lot]
    vehicles: list[Vehicle]
    ambient_at: object          # hour_of_day -> forecast C
    realised_ambient_at: object  # forecast + noise
    seed: int


def band_of(dist_km: float) -> str:
    return "near" if dist_km <= 25 else ("mid" if dist_km <= 60 else "far")


def make_episode(hub: str, all_facilities: list[dict], temps_by_day: list[list[float]],
                 seed: int, n_facilities: int = 40) -> Episode:
    rng = random.Random(seed)
    depot = HUBS[hub]
    near = []
    for f in all_facilities:
        d = haversine_km(depot, (f["lat"], f["lon"]))
        if d <= 115:
            near.append((d, f))
    rng.shuffle(near)
    # Stratify so far facilities are represented, not only city-centre ones.
    chosen, quotas = [], {"near": 0.4, "mid": 0.35, "far": 0.25}
    by_band = {"near": [], "mid": [], "far": []}
    for d, f in near:
        by_band[band_of(d)].append((d, f))
    for band, q in quotas.items():
        chosen += by_band[band][:int(n_facilities * q)]
    if len(chosen) < n_facilities:
        rest = [x for x in near if x not in chosen]
        chosen += rest[:n_facilities - len(chosen)]
    facilities = []
    for d, f in chosen:
        lo, hi = DEMAND_RANGE.get(f["kind"], (100, 300))
        facilities.append(Facility(
            fid=str(f["id"]), name=f.get("name") or f["kind"], kind=f["kind"],
            lat=f["lat"], lon=f["lon"], demand=rng.randint(lo, hi),
            band=band_of(d)))
    total_demand = sum(f.demand for f in facilities)
    supply = int(total_demand * rng.uniform(0.88, 1.05))
    lots, left, i = [], supply, 0
    while left > 0:
        doses = min(left, rng.randint(1500, 6000))
        u = rng.random()
        if u < 0.30:      # short-dated: expires during/soon after dispatch day
            expiry = rng.uniform(7, 30)
        elif u < 0.65:
            expiry = rng.uniform(30, 240)
        else:
            expiry = rng.uniform(240, 1440)
        budget = rng.choice([1.5, 3.0, 6.0, 10.0])  # degree-hours >8C
        lots.append(Lot(f"L{i:02d}", doses, expiry, budget))
        left -= doses
        i += 1
    vehicles = [Vehicle(f"V{j}", rng.choice([4500, 5500, 6500]),
                        coldbox_k=rng.choice([0.035, 0.045, 0.055]))
                for j in range(6)]
    day = temps_by_day[rng.randrange(len(temps_by_day))]
    noise = [rng.gauss(0, 0.8) for _ in range(24)]
    ambient_at = lambda h: day[int(h) % 24]
    realised = lambda h: day[int(h) % 24] + noise[int(h) % 24]
    return Episode(hub, depot, facilities, lots, vehicles,
                   ambient_at, realised, seed)


def evaluate(plan: Plan, ep: Episode, rng: random.Random) -> dict:
    """Realised outcome: per-leg delay (lognormal + closure events)."""
    lot_by_id = {l.lot_id: l for l in ep.lots}
    usable = spoiled = expired = 0
    band_usable: dict[str, int] = {}
    band_demand: dict[str, int] = {}
    for f in ep.facilities:
        band_demand[f.band] = band_demand.get(f.band, 0) + f.demand
    total_km = 0.0
    for route in plan.routes:
        total_km += route_km(ep.depot, route)
        t, pos = route.depart_hour, ep.depot
        for stop in route.stops:
            leg = leg_hours(pos, stop.facility.pos)
            delay = leg * (math.exp(rng.gauss(0, 0.16)) - 1)
            u = rng.random()
            if u > 0.90:
                delay += rng.uniform(1.5, 3.0)
            elif u > 0.68:
                delay += rng.uniform(0.4, 1.0)
            t += leg + max(0.0, delay)
            for lot_id, doses in stop.allocations:
                lot = lot_by_id[lot_id]
                if t > lot.expiry_hours:
                    expired += doses
                elif degree_hours(t, route.depart_hour, ep.realised_ambient_at,
                                  route.vehicle.coldbox_k) > lot.thermal_budget:
                    spoiled += doses
                else:
                    usable += doses
                    band_usable[stop.facility.band] = \
                        band_usable.get(stop.facility.band, 0) + doses
            t += SERVICE_MIN / 60
            pos = stop.facility.pos
    demand = sum(band_demand.values())
    coverage = {b: band_usable.get(b, 0) / max(1, band_demand[b])
                for b in band_demand}
    return {
        "usable": usable, "demand": demand,
        "usable_rate": usable / max(1, demand),
        "spoiled_thermal": spoiled, "expired_in_transit": expired,
        "km": total_km, "worst_band_coverage": min(coverage.values()),
        "coverage_by_band": coverage,
        "planned_doses": plan.planned_doses(),
        "unassigned": len(plan.unassigned),
    }
