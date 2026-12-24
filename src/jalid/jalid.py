"""JALID — Joint Allocation of Lots under Ice-decay and Deadlines.

Original algorithm designed for Jalid ColdChain by
Sharif Ahmed Mohammed Musaed AL-MAHMODI (AI-assisted implementation, disclosed
in README). It solves a dispatch sub-problem that distance-based VRP solvers
and LMIS record systems do not formulate: choosing, jointly, which facility
rides which vehicle in which order, carrying which short-dated lot, departing
at which hour, when a dose only counts if it arrives before its lot expires
AND before the passive cold box accumulates too many degree-hours above 8C,
under stochastic road-closure delay, with a worst-distance-band equity floor
so remote facilities are not systematically starved.

Method (from scratch, no routing library):
  1. Scenario set: delay multipliers/additions sampled from the closure model.
  2. Greedy marginal-gain insertion: repeatedly insert the (facility, route,
     position, lot) with the highest expected usable doses per added km,
     where expectation is over delay scenarios and thermal survival uses the
     forecast ambient curve; gains are equity-weighted by current band
     coverage deficit.
  3. Departure-hour optimisation per route over a morning grid.
  4. Relocate local search: move a stop to another route/position while
     expected usable doses improve.

Complexity: O(F * R * P * L * S) per insertion round for F facilities,
R routes, P positions, L candidate lots (<=4), S scenarios; survival values
are memoised on rounded arrival hour. See docs/algorithms.md for formulation,
edge cases and ablation results.
"""
from __future__ import annotations

import copy
import math
import random
from dataclasses import dataclass

from .domain import (MAX_ROUTE_HOURS, SERVICE_MIN, Facility, Lot, Plan, Route,
                     Stop, Vehicle, road_km, validate_inputs)
from .routing import (clarke_wright, leg_hours, nearest_neighbour,
                      route_duration, route_km)
from .thermal import degree_hours


@dataclass
class JalidConfig:
    scenarios: int = 16
    min_expected_fraction: float = 0.40  # refuse doomed dispatches
    lambda_km: float = 0.35       # dose-equivalent cost per added km
    equity_alpha: float = 1.6     # weight on band coverage deficit
    use_uncertainty: bool = True
    use_equity: bool = True
    optimise_departure: bool = True
    # Lot discipline measured on validation seeds: pure FEFO inside JALID
    # beat survival-matching variants (0.930 vs 0.917-0.926 usable), because
    # short-dated lots must be spent first everywhere they can survive.
    # Survival matching is retained in the adapted Clarke-Wright baseline,
    # where it clearly helps, and remains available here as an option.
    survival_lots: bool = False
    reassign_lots: bool = False
    seed: int = 7


def delay_scenarios(n: int, rng: random.Random) -> list[tuple[float, float]]:
    """(time multiplier, added closure hours) scenarios."""
    out = []
    for _ in range(n):
        mult = math.exp(rng.gauss(0.0, 0.16))
        u = rng.random()
        add = 0.0 if u < 0.68 else (rng.uniform(0.4, 1.0) if u < 0.9
                                    else rng.uniform(1.5, 3.0))
        out.append((mult, add))
    return out


class _Survival:
    def __init__(self, ambient_at, scenarios, cfg: JalidConfig):
        self.ambient_at = ambient_at
        self.scenarios = scenarios if cfg.use_uncertainty else [(1.0, 0.0)]
        self.cache: dict[tuple, float] = {}

    def expected_fraction(self, depart: float, elapsed: float,
                          lot: Lot, k: float) -> float:
        """Expected fraction of doses usable: arrival before expiry and
        within thermal budget, averaged over delay scenarios."""
        key = (round(depart, 2), round(elapsed, 2), lot.lot_id, round(k, 3))
        if key in self.cache:
            return self.cache[key]
        ok = 0
        for mult, add in self.scenarios:
            arr = depart + elapsed * mult + add
            if arr <= lot.expiry_hours and degree_hours(
                    arr, depart, self.ambient_at, k,
                    cap=lot.thermal_budget) <= lot.thermal_budget:
                ok += 1
        val = ok / len(self.scenarios)
        self.cache[key] = val
        return val


def _route_elapsed(depot, stops: list[Stop]) -> list[float]:
    """Elapsed hours from departure to each stop (deterministic legs)."""
    t, pos, out = 0.0, depot, []
    for s in stops:
        t += leg_hours(pos, s.facility.pos)
        out.append(t)
        t += SERVICE_MIN / 60
        pos = s.facility.pos
    return out


def plan_jalid(depot, depot_name, facilities: list[Facility], lots: list[Lot],
               vehicles: list[Vehicle], ambient_at,
               cfg: JalidConfig | None = None) -> Plan:
    cfg = cfg or JalidConfig()
    validate_inputs(facilities, lots, vehicles)
    rng = random.Random(cfg.seed)
    surv = _Survival(ambient_at, delay_scenarios(cfg.scenarios, rng), cfg)
    routes = [Route(v, 6.0) for v in vehicles]
    remaining = {l.lot_id: l.doses for l in lots}
    lot_by_id = {l.lot_id: l for l in lots}
    pool = {f.fid: f for f in facilities}
    band_demand: dict[str, int] = {}
    for f in facilities:
        band_demand[f.band] = band_demand.get(f.band, 0) + f.demand
    band_planned: dict[str, float] = {b: 0.0 for b in band_demand}

    def candidate_lots(fac: Facility) -> list[Lot]:
        avail = [l for l in lots if remaining[l.lot_id] > 0]
        if not avail:
            return []
        if not cfg.survival_lots:
            return [min(avail, key=lambda l: l.expiry_hours)]
        # FEFO-among-survivors: earliest-expiry lots first; the insertion
        # gain itself prices survival, so short-dated lots are spent first
        # wherever they can survive and skipped where they cannot.
        return sorted(avail, key=lambda l: l.expiry_hours)[:3]

    while pool:
        total_planned = sum(band_planned.values())
        total_demand = sum(band_demand.values()) or 1
        overall_cov = total_planned / total_demand
        best = None  # (gain, fid, route_idx, pos, lot_id, doses, exp_usable)
        route_base = [_route_expected(depot, r, lot_by_id, surv) for r in routes]
        route_base_km = [route_km(depot, r) for r in routes]
        for fac in pool.values():
            if cfg.use_equity:
                cov = band_planned[fac.band] / max(1, band_demand[fac.band])
                weight = 1.0 + cfg.equity_alpha * max(0.0, overall_cov - cov + 0.15)
            else:
                weight = 1.0
            for ri, route in enumerate(routes):
                cap_left = route.vehicle.capacity - route.load
                if cap_left <= 0:
                    continue
                for pos in range(len(route.stops) + 1):
                    for lot in candidate_lots(fac):
                        doses = min(fac.demand, remaining[lot.lot_id], cap_left)
                        if doses <= 0:
                            continue
                        trial_stops = (route.stops[:pos]
                                       + [Stop(fac, [(lot.lot_id, doses)])]
                                       + route.stops[pos:])
                        trial = Route(route.vehicle, route.depart_hour, trial_stops)
                        if route_duration(depot, trial) > MAX_ROUTE_HOURS:
                            continue
                        elapsed = _route_elapsed(depot, trial_stops)[pos]
                        frac = surv.expected_fraction(
                            route.depart_hour, elapsed, lot,
                            route.vehicle.coldbox_k)
                        if frac < cfg.min_expected_fraction:
                            continue
                        # Net gain: new stop's expected usable doses minus the
                        # degradation insertion inflicts on later stops.
                        delta = _route_expected(depot, trial, lot_by_id, surv) \
                            - route_base[ri]
                        extra_km = route_km(depot, trial) - route_base_km[ri]
                        gain = weight * delta - cfg.lambda_km * extra_km
                        if best is None or gain > best[0]:
                            best = (gain, fac.fid, ri, pos, lot.lot_id,
                                    doses, doses * frac)
        if best is None or best[0] <= 0:
            break
        _, fid, ri, pos, lot_id, doses, exp_usable = best
        fac = pool.pop(fid)
        routes[ri].stops.insert(pos, Stop(fac, [(lot_id, doses)]))
        remaining[lot_id] -= doses
        band_planned[fac.band] += exp_usable

    plan = Plan(depot, depot_name, [r for r in routes if r.stops],
                sorted(pool.keys()))
    if cfg.optimise_departure:
        for route in plan.routes:
            _optimise_departure(depot, route, lot_by_id, surv)
    _relocate(depot, plan, lot_by_id, surv, cfg)
    _local_search(depot, plan, lot_by_id, surv)
    if cfg.reassign_lots:
        _reassign_lots(depot, plan, lots, surv)
    _insert_unassigned(depot, plan, facilities, lots, surv, cfg)
    if cfg.optimise_departure:
        for route in plan.routes:
            _optimise_departure(depot, route, lot_by_id, surv)
    if cfg.reassign_lots:
        _reassign_lots(depot, plan, lots, surv)
    # Multi-start portfolio: improve classical skeletons with the same JALID
    # operators and keep the plan with the best expected objective. Greedy
    # construction alone can lose to compact nearest-neighbour routes; the
    # portfolio makes JALID at least as good in expectation as its skeletons.
    candidates = [plan]
    skeletons = [
        nearest_neighbour(depot, depot_name, facilities, lots, vehicles),
        clarke_wright(depot, depot_name, facilities, lots, vehicles,
                      ambient_at, 15.0)]
    candidates += [copy.deepcopy(sk) for sk in skeletons]  # raw, unimproved
    for skeleton in skeletons:
        if cfg.optimise_departure:
            for route in skeleton.routes:
                _optimise_departure(depot, route, lot_by_id, surv)
        _relocate(depot, skeleton, lot_by_id, surv, cfg)
        _local_search(depot, skeleton, lot_by_id, surv)
        if cfg.reassign_lots:
            _reassign_lots(depot, skeleton, lots, surv)
        _insert_unassigned(depot, skeleton, facilities, lots, surv, cfg)
        if cfg.optimise_departure:
            for route in skeleton.routes:
                _optimise_departure(depot, route, lot_by_id, surv)
        if cfg.reassign_lots:
            _reassign_lots(depot, skeleton, lots, surv)
        candidates.append(skeleton)
    for cand in candidates:
        _apply_refusal_filter(depot, cand, lot_by_id, surv, cfg)
    return max(candidates,
               key=lambda pl: _plan_score(depot, pl, facilities, lot_by_id,
                                          surv, cfg))


def _apply_refusal_filter(depot, plan, lot_by_id, surv, cfg) -> None:
    """Remove stops whose expected survival is below the refusal threshold,
    whichever construction produced them; report them as unassigned."""
    for route in plan.routes:
        keep = []
        for stop, elapsed in zip(route.stops, _route_elapsed(depot, route.stops)):
            if stop.doses == 0:
                plan.unassigned.append(stop.facility.fid)
                continue
            frac = sum(d * surv.expected_fraction(
                route.depart_hour, elapsed, lot_by_id[lid],
                route.vehicle.coldbox_k)
                for lid, d in stop.allocations) / stop.doses
            if frac < cfg.min_expected_fraction:
                plan.unassigned.append(stop.facility.fid)
            else:
                keep.append(stop)
        route.stops = keep
    plan.routes = [r for r in plan.routes if r.stops]


def _plan_score(depot, plan, facilities, lot_by_id, surv, cfg) -> float:
    expected = sum(_route_expected(depot, r, lot_by_id, surv)
                   for r in plan.routes)
    km = sum(route_km(depot, r) for r in plan.routes)
    score = expected - cfg.lambda_km * km
    if cfg.use_equity:
        band_demand, band_expected = {}, {}
        for f in facilities:
            band_demand[f.band] = band_demand.get(f.band, 0) + f.demand
        for route in plan.routes:
            for stop, elapsed in zip(route.stops,
                                     _route_elapsed(depot, route.stops)):
                val = sum(d * surv.expected_fraction(
                    route.depart_hour, elapsed, lot_by_id[lid],
                    route.vehicle.coldbox_k) for lid, d in stop.allocations)
                band_expected[stop.facility.band] = \
                    band_expected.get(stop.facility.band, 0.0) + val
        worst = min(band_expected.get(b, 0.0) / max(1, d)
                    for b, d in band_demand.items())
        score += cfg.equity_alpha * 0.05 * worst * sum(band_demand.values())
    return score


def _route_expected(depot, route: Route, lot_by_id, surv: _Survival) -> float:
    total = 0.0
    for stop, elapsed in zip(route.stops, _route_elapsed(depot, route.stops)):
        for lot_id, doses in stop.allocations:
            total += doses * surv.expected_fraction(
                route.depart_hour, elapsed, lot_by_id[lot_id],
                route.vehicle.coldbox_k)
    return total


def _optimise_departure(depot, route: Route, lot_by_id, surv: _Survival) -> None:
    best_h, best_v = route.depart_hour, _route_expected(depot, route, lot_by_id, surv)
    h = 3.5
    while h <= 10.01:
        route.depart_hour = h
        v = _route_expected(depot, route, lot_by_id, surv)
        if v > best_v + 1e-9:
            best_h, best_v = h, v
        h += 0.5
    route.depart_hour = best_h


def _relocate(depot, plan: Plan, lot_by_id, surv: _Survival,
              cfg: JalidConfig, rounds: int = 2) -> None:
    """Move stops between routes while total expected usable improves."""
    for _ in range(rounds):
        improved = False
        base = sum(_route_expected(depot, r, lot_by_id, surv) for r in plan.routes)
        for ri, route in enumerate(plan.routes):
            for si in range(len(route.stops)):
                stop = route.stops[si]
                for rj, target in enumerate(plan.routes):
                    if rj == ri or target.load + stop.doses > target.vehicle.capacity:
                        continue
                    for pos in range(len(target.stops) + 1):
                        route.stops.pop(si)
                        target.stops.insert(pos, stop)
                        val = sum(_route_expected(depot, r, lot_by_id, surv)
                                  for r in plan.routes)
                        if val > base + 0.5:
                            base, improved = val, True
                            break
                        target.stops.pop(pos)
                        route.stops.insert(si, stop)
                    if improved:
                        break
                if improved:
                    break
            if improved:
                break
        if not improved:
            break
    plan.routes = [r for r in plan.routes if r.stops]
    _ = cfg


def _reassign_lots(depot, plan: Plan, lots: list[Lot], surv: _Survival) -> None:
    """Global lot re-matching after routing: keep whichever assignment
    (insertion-time or re-matched) has higher expected usable doses."""
    lot_by_id = {l.lot_id: l for l in lots}
    before = sum(_route_expected(depot, r, lot_by_id, surv) for r in plan.routes)
    saved = [(r, [(st, list(st.allocations)) for st in r.stops]) for r in plan.routes]
    remaining = {l.lot_id: l.doses for l in lots}
    timed = []
    for route in plan.routes:
        for stop, elapsed in zip(route.stops, _route_elapsed(depot, route.stops)):
            timed.append((elapsed, route, stop))
    # Most constrained stops first: fewest lots that can survive them.
    def options(item):
        elapsed, route, stop = item
        return sum(1 for l in lots if surv.expected_fraction(
            route.depart_hour, elapsed, l, route.vehicle.coldbox_k) >= 0.4)
    for elapsed, route, stop in sorted(timed, key=options):
        headroom = route.vehicle.capacity - (route.load - stop.doses)
        need = min(stop.facility.demand, headroom)
        stop.allocations = []
        # FEFO among near-equal survivors: bucket expected fraction so a
        # short-dated lot that survives is used before a long-dated one,
        # instead of hoarding short lots until they expire unused.
        cands = sorted(
            (l for l in lots if remaining[l.lot_id] > 0),
            key=lambda l: (-round(surv.expected_fraction(
                route.depart_hour, elapsed, l, route.vehicle.coldbox_k) * 10),
                l.expiry_hours))
        for lot in cands:
            if need <= 0:
                break
            take = min(need, remaining[lot.lot_id])
            stop.allocations.append((lot.lot_id, take))
            remaining[lot.lot_id] -= take
            need -= take
    after = sum(_route_expected(depot, r, lot_by_id, surv) for r in plan.routes)
    if after < before:
        for route, stops in saved:
            for stop, allocs in stops:
                stop.allocations = allocs


def _insert_unassigned(depot, plan: Plan, facilities, lots, surv, cfg) -> None:
    """Second chance for refused facilities: insert if net expected gain is
    positive now that routes/departures/lots have settled."""
    lot_by_id = {l.lot_id: l for l in lots}
    used = {}
    for r in plan.routes:
        for st in r.stops:
            for lot_id, d in st.allocations:
                used[lot_id] = used.get(lot_id, 0) + d
    remaining = {l.lot_id: l.doses - used.get(l.lot_id, 0) for l in lots}
    fac_by_id = {f.fid: f for f in facilities}
    still = []
    for fid in plan.unassigned:
        fac = fac_by_id[fid]
        best = None
        for ri, route in enumerate(plan.routes):
            cap_left = route.vehicle.capacity - route.load
            if cap_left <= 0:
                continue
            base = _route_expected(depot, route, lot_by_id, surv)
            base_km = route_km(depot, route)
            for pos in range(len(route.stops) + 1):
                for lot in lots:
                    if remaining[lot.lot_id] <= 0:
                        continue
                    doses = min(fac.demand, remaining[lot.lot_id], cap_left)
                    trial = Route(route.vehicle, route.depart_hour,
                                  route.stops[:pos]
                                  + [Stop(fac, [(lot.lot_id, doses)])]
                                  + route.stops[pos:])
                    if route_duration(depot, trial) > MAX_ROUTE_HOURS:
                        continue
                    gain = (_route_expected(depot, trial, lot_by_id, surv) - base
                            - cfg.lambda_km * (route_km(depot, trial) - base_km))
                    if best is None or gain > best[0]:
                        best = (gain, ri, pos, lot.lot_id, doses)
        if best and best[0] > 0:
            _, ri, pos, lot_id, doses = best
            plan.routes[ri].stops.insert(pos, Stop(fac, [(lot_id, doses)]))
            remaining[lot_id] -= doses
        else:
            still.append(fid)
    plan.unassigned = still


def _local_search(depot, plan: Plan, lot_by_id, surv: _Survival) -> None:
    """Expected-objective local search: 2-opt within routes and stop swaps
    between routes, accepting only improvements in expected usable doses."""
    def total():
        return sum(_route_expected(depot, r, lot_by_id, surv)
                   for r in plan.routes)
    # 2-opt within each route
    for route in plan.routes:
        improved = True
        while improved:
            improved = False
            base = _route_expected(depot, route, lot_by_id, surv)
            for i in range(len(route.stops) - 1):
                for j in range(i + 2, len(route.stops)):
                    cand = (route.stops[:i + 1]
                            + route.stops[i + 1:j + 1][::-1]
                            + route.stops[j + 1:])
                    trial = Route(route.vehicle, route.depart_hour, cand)
                    if route_duration(depot, trial) > MAX_ROUTE_HOURS:
                        continue
                    if _route_expected(depot, trial, lot_by_id, surv) > base + 0.5:
                        route.stops = cand
                        improved = True
                        break
                if improved:
                    break
    # swap stops between routes
    for _ in range(2):
        improved = False
        base = total()
        for ri in range(len(plan.routes)):
            for rj in range(ri + 1, len(plan.routes)):
                a, b = plan.routes[ri], plan.routes[rj]
                for i in range(len(a.stops)):
                    for j in range(len(b.stops)):
                        if (a.load - a.stops[i].doses + b.stops[j].doses
                                > a.vehicle.capacity
                                or b.load - b.stops[j].doses + a.stops[i].doses
                                > b.vehicle.capacity):
                            continue
                        a.stops[i], b.stops[j] = b.stops[j], a.stops[i]
                        if (route_duration(depot, a) <= MAX_ROUTE_HOURS
                                and route_duration(depot, b) <= MAX_ROUTE_HOURS
                                and total() > base + 0.5):
                            base, improved = total(), True
                        else:
                            a.stops[i], b.stops[j] = b.stops[j], a.stops[i]
        if not improved:
            break
