"""Classical routing baselines and the adapted Clarke-Wright variant.

Adaptation (documented in docs/algorithms.md): Clarke & Wright (1964) savings
are penalised by the thermal exposure a merge creates, and lots are matched to
stops by survival instead of pure FEFO. Plain Clarke-Wright (distance only,
FEFO lots) is kept as the unmodified before-version for measurement.
"""
from __future__ import annotations

from .domain import (MAX_ROUTE_HOURS, SERVICE_MIN, SPEED_KMH, Facility, Lot,
                     Plan, Route, Stop, Vehicle, road_km, validate_inputs)
from .thermal import degree_hours


def leg_hours(a, b) -> float:
    return road_km(a, b) / SPEED_KMH


def route_arrivals(depot, route: Route) -> list[float]:
    """Deterministic arrival hour at each stop."""
    t = route.depart_hour
    pos = depot
    out = []
    for s in route.stops:
        t += leg_hours(pos, s.facility.pos)
        out.append(t)
        t += SERVICE_MIN / 60
        pos = s.facility.pos
    return out


def route_km(depot, route: Route) -> float:
    pos, total = depot, 0.0
    for s in route.stops:
        total += road_km(pos, s.facility.pos)
        pos = s.facility.pos
    return total + (road_km(pos, depot) if route.stops else 0.0)


def route_duration(depot, route: Route) -> float:
    if not route.stops:
        return 0.0
    arr = route_arrivals(depot, route)
    return (arr[-1] - route.depart_hour + SERVICE_MIN / 60
            + leg_hours(route.stops[-1].facility.pos, depot))


def two_opt(depot, stops: list[Stop]) -> list[Stop]:
    """Distance 2-opt on a stop sequence."""
    def km(seq):
        pos, tot = depot, 0.0
        for s in seq:
            tot += road_km(pos, s.facility.pos)
            pos = s.facility.pos
        return tot + road_km(pos, depot)
    best, improved = list(stops), True
    while improved:
        improved = False
        for i in range(len(best) - 1):
            for j in range(i + 2, len(best)):
                cand = best[:i + 1] + best[i + 1:j + 1][::-1] + best[j + 1:]
                if km(cand) < km(best) - 1e-9:
                    best, improved = cand, True
    return best


def _assign_lots_fefo(plan: Plan, lots: list[Lot]) -> None:
    """Earliest-expiry lot first, regardless of route length (common practice)."""
    remaining = {l.lot_id: l.doses for l in lots}
    order = sorted(lots, key=lambda l: l.expiry_hours)
    for route in plan.routes:
        for stop in route.stops:
            need = stop.facility.demand
            for lot in order:
                if remaining[lot.lot_id] > 0 and need > 0:
                    take = min(need, remaining[lot.lot_id])
                    stop.allocations.append((lot.lot_id, take))
                    remaining[lot.lot_id] -= take
                    need -= take


def _assign_lots_survival(plan: Plan, lots: list[Lot], ambient_at) -> None:
    """Match lots to stops so short-dated / heat-sensitive lots ride short,
    cool routes: process stops by arrival, pick the lot with earliest expiry
    that still survives that arrival; fall back to largest thermal budget."""
    remaining = {l.lot_id: l.doses for l in lots}
    by_id = {l.lot_id: l for l in lots}
    timed = []
    for route in plan.routes:
        for stop, arr in zip(route.stops, route_arrivals(plan.depot, route)):
            timed.append((arr, route, stop))
    for arr, route, stop in sorted(timed, key=lambda x: x[0]):
        need = stop.facility.demand
        cands = [l for l in lots if remaining[l.lot_id] > 0]
        def survives(lot):
            return (arr <= lot.expiry_hours and
                    degree_hours(arr, route.depart_hour, ambient_at,
                                 route.vehicle.coldbox_k) <= lot.thermal_budget)
        ok = sorted([l for l in cands if survives(l)], key=lambda l: l.expiry_hours)
        rest = sorted([l for l in cands if l not in ok],
                      key=lambda l: -l.thermal_budget)
        for lot in ok + rest:
            if need <= 0:
                break
            take = min(need, remaining[lot.lot_id])
            if take > 0:
                stop.allocations.append((lot.lot_id, take))
                remaining[lot.lot_id] -= take
                need -= take
        _ = by_id


def nearest_neighbour(depot, depot_name, facilities, lots, vehicles,
                      depart_hour=8.0) -> Plan:
    validate_inputs(facilities, lots, vehicles)
    plan = Plan(depot, depot_name)
    pool = list(facilities)
    for veh in vehicles:
        route = Route(veh, depart_hour)
        pos, load = depot, 0
        while pool:
            nxt = None
            for cand in sorted(pool, key=lambda f: road_km(pos, f.pos)):
                trial = route.stops + [Stop(cand)]
                if load + cand.demand <= veh.capacity and \
                        route_duration(depot, Route(veh, depart_hour, trial)) <= MAX_ROUTE_HOURS:
                    nxt = cand
                    break
            if nxt is None:
                break
            route.stops.append(Stop(nxt))
            load += nxt.demand
            pos = nxt.pos
            pool.remove(nxt)
        if route.stops:
            plan.routes.append(route)
    plan.unassigned = [f.fid for f in pool]
    _assign_lots_fefo(plan, lots)
    return plan


def clarke_wright(depot, depot_name, facilities, lots, vehicles, ambient_at,
                  thermal_beta: float = 0.0, depart_hour: float = 8.0) -> Plan:
    """Parallel Clarke-Wright savings. thermal_beta=0 is the original 1964
    method; beta>0 is Jalid's adapted variant (savings in km minus beta times
    added degree-hours of exposure for the merged tail stop)."""
    validate_inputs(facilities, lots, vehicles)
    fac = {f.fid: f for f in facilities}
    routes: dict[str, list[str]] = {f.fid: [f.fid] for f in facilities}
    load = {f.fid: f.demand for f in facilities}
    owner = {f.fid: f.fid for f in facilities}
    max_cap = max(v.capacity for v in vehicles)
    savings = []
    for a in facilities:
        for b in facilities:
            if a.fid == b.fid:
                continue
            s = road_km(depot, a.pos) + road_km(depot, b.pos) - road_km(a.pos, b.pos)
            if thermal_beta > 0:
                arr_b = depart_hour + leg_hours(depot, a.pos) + SERVICE_MIN / 60 \
                    + leg_hours(a.pos, b.pos)
                s -= thermal_beta * degree_hours(arr_b, depart_hour, ambient_at, 0.045)
            savings.append((s, a.fid, b.fid))
    for s, a, b in sorted(savings, reverse=True):
        ra, rb = owner[a], owner[b]
        if ra == rb or routes[ra][-1] != a or routes[rb][0] != b:
            continue
        if load[ra] + load[rb] > max_cap:
            continue
        merged = [Stop(fac[f]) for f in routes[ra] + routes[rb]]
        if route_duration(depot, Route(vehicles[0], depart_hour, merged)) > MAX_ROUTE_HOURS:
            continue
        routes[ra] = routes[ra] + routes[rb]
        load[ra] += load[rb]
        for fid in routes[rb]:
            owner[fid] = ra
        del routes[rb]
    seqs = sorted(routes.values(), key=lambda r: -sum(fac[f].demand for f in r))
    plan = Plan(depot, depot_name)
    used = set()
    for veh in sorted(vehicles, key=lambda v: -v.capacity):
        if not seqs:
            break
        seq, load_seq = seqs.pop(0), 0
        take = []
        for fid in seq:
            if load_seq + fac[fid].demand <= veh.capacity:
                take.append(fid)
                load_seq += fac[fid].demand
            else:
                seqs.append([fid])
        if not take:
            continue
        stops = [Stop(fac[fid]) for fid in take]
        route = Route(veh, depart_hour, two_opt(depot, stops))
        plan.routes.append(route)
        used.update(take)
    plan.unassigned = [f.fid for f in facilities if f.fid not in used]
    if thermal_beta > 0:
        _assign_lots_survival(plan, lots, ambient_at)
    else:
        _assign_lots_fefo(plan, lots)
    return plan
