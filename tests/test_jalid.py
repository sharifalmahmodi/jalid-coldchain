import json
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from jalid.domain import Facility, Lot, Vehicle, haversine_km
from jalid.forecast import HarmonicForecaster, mae
from jalid.jalid import JalidConfig, delay_scenarios, plan_jalid
from jalid.report import arabic_manifest, plan_to_dict
from jalid.routing import clarke_wright, nearest_neighbour, route_duration, two_opt
from jalid.domain import Stop
from jalid.simulator import evaluate, make_episode
from jalid.store import Store
from jalid.thermal import box_temperature, degree_hours, mean_kinetic_temperature
from jalid.worker import run_once

DEPOT = (15.3694, 44.1910)


def sample_day(n=20, seed=3):
    rng = random.Random(seed)
    facs = []
    for i in range(n):
        lat, lon = DEPOT[0] + rng.uniform(-0.6, 0.6), DEPOT[1] + rng.uniform(-0.6, 0.6)
        d = haversine_km(DEPOT, (lat, lon))
        band = "near" if d <= 25 else ("mid" if d <= 60 else "far")
        facs.append(Facility(f"F{i}", f"Facility {i}", "clinic", lat, lon,
                             rng.randint(150, 700), band))
    lots = [Lot("L1", 2000, 12.0, 3.0), Lot("L2", 4000, 200.0, 6.0),
            Lot("L3", 6000, 900.0, 10.0)]
    vehicles = [Vehicle(f"V{j}", 5000) for j in range(4)]
    temps = [25 + 6 * max(0.0, 1 - abs(h - 14) / 8) for h in range(24)]
    return facs, lots, vehicles, (lambda h: temps[int(h) % 24])


def test_haversine_known_distance():
    # Sanaa -> Aden is roughly 300 km straight-line.
    d = haversine_km((15.3694, 44.1910), (12.7855, 45.0187))
    assert 280 < d < 330


def test_thermal_hold_then_warm():
    assert box_temperature(3, 35, 0.045) == 4.0
    assert box_temperature(12, 35, 0.045) > 8.0
    assert degree_hours(5, 0, lambda h: 35.0, 0.045) == 0.0
    assert degree_hours(14, 0, lambda h: 35.0, 0.045) > 0


def test_degree_hours_cap_early_exit():
    full = degree_hours(20, 0, lambda h: 40.0, 0.05)
    capped = degree_hours(20, 0, lambda h: 40.0, 0.05, cap=1.0)
    assert 1.0 < capped < full


def test_degree_hours_constant_ambient_matches_closed_form():
    # Exact integrator must reproduce the analytic constant-ambient result.
    import math
    for amb, k, dur in [(35, 0.045, 14), (28, 0.035, 20), (40, 0.055, 9)]:
        s = -math.log((amb - 8) / (amb - 4)) / k
        h = dur - 6
        expected = (amb - 8) * (h - s) + (amb - 4) / k * (
            math.exp(-k * h) - math.exp(-k * s))
        assert abs(degree_hours(dur, 0, lambda _h: amb, k) - expected) < 1e-9


def test_degree_hours_remembers_hot_afternoon():
    # Regression (0.2.0): a trip through a hot afternoon into a cool evening
    # must accumulate more damage than the same trip at the evening ambient
    # throughout; the pre-0.2.0 instantaneous-ambient form scored them alike.
    hot_then_cool = lambda h: 38.0 if 12 <= h % 24 < 18 else 22.0
    cool_all_day = lambda h: 22.0
    assert degree_hours(22, 8, hot_then_cool, 0.045) > \
        degree_hours(22, 8, cool_all_day, 0.045) + 0.5
    # And a cool morning before a hot noon must not be scored as hot all along.
    cool_then_hot = lambda h: 38.0 if h % 24 >= 12 else 22.0
    hot_all_day = lambda h: 38.0
    assert degree_hours(20, 4, cool_then_hot, 0.045) < \
        degree_hours(20, 4, hot_all_day, 0.045) - 0.5


def test_mkt_between_min_max():
    mkt = mean_kinetic_temperature([2, 4, 6, 8, 12])
    assert 2 < mkt < 12


def test_delay_scenarios_shape():
    sc = delay_scenarios(50, random.Random(1))
    assert len(sc) == 50 and all(m > 0 and a >= 0 for m, a in sc)


def test_jalid_plan_respects_capacity_and_duration():
    facs, lots, vehicles, ambient = sample_day()
    plan = plan_jalid(DEPOT, "Sanaa", facs, lots, vehicles, ambient)
    assert plan.routes
    for route in plan.routes:
        assert route.load <= route.vehicle.capacity
        assert route_duration(DEPOT, route) <= 10.5 + 1e-6
    assigned = [s.facility.fid for r in plan.routes for s in r.stops]
    assert len(assigned) == len(set(assigned))
    assert set(assigned) | set(plan.unassigned) == {f.fid for f in facs}


def test_jalid_never_overallocates_lots():
    facs, lots, vehicles, ambient = sample_day()
    plan = plan_jalid(DEPOT, "Sanaa", facs, lots, vehicles, ambient)
    used = {}
    for r in plan.routes:
        for s in r.stops:
            for lid, d in s.allocations:
                used[lid] = used.get(lid, 0) + d
    for lot in lots:
        assert used.get(lot.lot_id, 0) <= lot.doses


def test_jalid_refuses_doomed_short_lot_far():
    # Only lot expires in 2h; far facility cannot be reached in time.
    far = Facility("FAR", "Far", "clinic", DEPOT[0] + 1.2, DEPOT[1], 300, "far")
    near = Facility("NEAR", "Near", "clinic", DEPOT[0] + 0.05, DEPOT[1], 300, "near")
    plan = plan_jalid(DEPOT, "Sanaa", [far, near], [Lot("L", 600, 6.5, 10.0)],
                      [Vehicle("V", 5000)], lambda h: 25.0)
    assigned = {s.facility.fid for r in plan.routes for s in r.stops}
    assert "NEAR" in assigned and "FAR" not in assigned


def test_baselines_produce_plans():
    facs, lots, vehicles, ambient = sample_day()
    for plan in (nearest_neighbour(DEPOT, "Sanaa", facs, lots, vehicles),
                 clarke_wright(DEPOT, "Sanaa", facs, lots, vehicles, ambient, 0.0),
                 clarke_wright(DEPOT, "Sanaa", facs, lots, vehicles, ambient, 15.0)):
        assert plan.planned_doses() > 0


def test_two_opt_never_worsens():
    facs, _, _, _ = sample_day(8)
    stops = [Stop(f) for f in facs]
    from jalid.routing import route_km
    from jalid.domain import Route
    before = route_km(DEPOT, Route(Vehicle("V", 9999), 8, stops))
    after = route_km(DEPOT, Route(Vehicle("V", 9999), 8, two_opt(DEPOT, stops)))
    assert after <= before + 1e-9


def test_forecaster_beats_flat_on_synthetic_cycle():
    series = [25 + 5 * math.sin(2 * math.pi * (i % 24) / 24)
              + 3 * math.sin(2 * math.pi * i / (24 * 365)) for i in range(24 * 400)]
    fc = HarmonicForecaster().fit(series[:24 * 365])
    pred = fc.predict_day(10)
    actual = series[24 * 365 + 9 * 24:24 * 365 + 10 * 24]
    assert mae(pred, actual) < 1.0


def test_episode_and_evaluate():
    facs = [{"id": i, "lat": DEPOT[0] + 0.01 * i, "lon": DEPOT[1],
             "kind": "clinic", "name": f"C{i}"} for i in range(60)]
    days = [[26.0] * 24 for _ in range(30)]
    ep = make_episode("Sanaa", facs, days, seed=5)
    plan = plan_jalid(ep.depot, "Sanaa", ep.facilities, ep.lots, ep.vehicles,
                      ep.ambient_at)
    r = evaluate(plan, ep, random.Random(1))
    assert 0 <= r["usable_rate"] <= 1 and r["km"] > 0


def test_store_and_worker(tmp_path):
    store = Store(tmp_path / "t.db")
    store.upsert_facilities([{"id": 1, "name": "A", "kind": "clinic",
                              "lat": 15.4, "lon": 44.2}], "Sanaa")
    assert store.stats()["facilities"] == 1
    facs, lots, vehicles, _ = sample_day(6)
    store.enqueue("plan", {
        "hub": "Sanaa",
        "facilities": [{"id": f.fid, "name": f.name, "kind": f.kind,
                        "lat": f.lat, "lon": f.lon, "demand": f.demand}
                       for f in facs],
        "lots": [{"lot_id": l.lot_id, "doses": l.doses,
                  "expiry_hours": l.expiry_hours,
                  "thermal_budget": l.thermal_budget} for l in lots],
        "vehicles": [{"vid": v.vid, "capacity": v.capacity} for v in vehicles]})
    assert run_once(store) is True
    assert store.stats()["plans"] == 1
    assert run_once(store) is False


def test_manifest_and_dict():
    facs, lots, vehicles, ambient = sample_day()
    plan = plan_jalid(DEPOT, "Sanaa", facs, lots, vehicles, ambient)
    text = arabic_manifest(plan)
    assert "قائمة توزيع" in text
    payload = plan_to_dict(plan)
    json.dumps(payload, ensure_ascii=False)
    assert payload["planned_doses"] == plan.planned_doses()


def test_ablation_flags_run():
    facs, lots, vehicles, ambient = sample_day(12)
    for cfg in (JalidConfig(use_equity=False),
                JalidConfig(use_uncertainty=False),
                JalidConfig(optimise_departure=False),
                JalidConfig(survival_lots=False)):
        plan = plan_jalid(DEPOT, "Sanaa", facs, lots, vehicles, ambient, cfg)
        assert plan.routes


def test_duplicate_ids_refused():
    # Regression (0.3.0): duplicate lot_id silently discarded one lot
    # record (400 of 800 doses planned); duplicate fid made stops and
    # unassigned ambiguous. Both must now refuse by name, in JALID and
    # in the classical baselines.
    import pytest
    from jalid.domain import InputContractError
    facs, lots, vehicles, ambient = sample_day()
    dup_lots = [Lot("L1", 400, 200.0, 10.0), Lot("L1", 400, 5.0, 10.0)]
    with pytest.raises(InputContractError, match="duplicate lot id"):
        plan_jalid(DEPOT, "Sanaa", facs, dup_lots, vehicles, ambient)
    dup_facs = facs + [Facility(facs[0].fid, "Copy", "clinic",
                                 facs[0].lat, facs[0].lon, 100, "near")]
    with pytest.raises(InputContractError, match="duplicate facility id"):
        plan_jalid(DEPOT, "Sanaa", dup_facs, lots, vehicles, ambient)
    with pytest.raises(InputContractError, match="duplicate facility id"):
        nearest_neighbour(DEPOT, "Sanaa", dup_facs, lots, vehicles)
    with pytest.raises(InputContractError, match="duplicate lot id"):
        clarke_wright(DEPOT, "Sanaa", facs, dup_lots, vehicles, ambient)
    dup_vehs = vehicles + [Vehicle(vehicles[0].vid, 1000)]
    with pytest.raises(InputContractError, match="duplicate vehicle id"):
        plan_jalid(DEPOT, "Sanaa", facs, lots, dup_vehs, ambient)


def test_invalid_quantities_refused():
    import pytest
    from jalid.domain import InputContractError
    facs, lots, vehicles, ambient = sample_day()
    bad = [Facility("FX", "Bad", "clinic", DEPOT[0], DEPOT[1], -5, "near")]
    with pytest.raises(InputContractError, match="demand"):
        plan_jalid(DEPOT, "Sanaa", bad, lots, vehicles, ambient)
    nan_fac = [Facility("FX", "Bad", "clinic", float("nan"), DEPOT[1], 5, "near")]
    with pytest.raises(InputContractError, match="lat"):
        plan_jalid(DEPOT, "Sanaa", nan_fac, lots, vehicles, ambient)
    with pytest.raises(InputContractError, match="coldbox_k"):
        plan_jalid(DEPOT, "Sanaa", facs, lots,
                   [Vehicle("V1", 1000, coldbox_k=0.0)], ambient)


def test_zero_quantities_still_legal():
    facs, lots, vehicles, ambient = sample_day()
    facs = facs + [Facility("FZERO", "Zero", "clinic",
                             DEPOT[0], DEPOT[1], 0, "near")]
    plan = plan_jalid(DEPOT, "Sanaa", facs, lots, vehicles, ambient)
    assert plan.routes


def _request_payload():
    return {"hub": "Sanaa",
            "facilities": [{"id": "F1", "name": "Clinic", "kind": "clinic",
                            "lat": 15.42, "lon": 44.24, "demand": 300}],
            "lots": [{"lot_id": "L1", "doses": 1000, "expiry_hours": 72.0,
                      "thermal_budget": 3.0}],
            "vehicles": [{"vid": "V1", "capacity": 1500, "coldbox_k": 0.3}],
            "hourly_temps": [30.0] * 24, "seed": 11}


def test_request_contract_refuses_by_name():
    # Regression (0.4.0): NaN temps made degree-hours accumulate nothing,
    # fractional/string/bool quantities were coerced, typo keys silently
    # defaulted, short temp lists and unknown hubs crashed unnamed.
    import copy
    import pytest
    from jalid.request import RequestContractError, parse_plan_request
    bad = []
    b = _request_payload(); b["hourly_temps"] = [float("nan")] * 24; bad.append(b)
    b = _request_payload(); b["hourly_temps"] = []; bad.append(b)
    b = _request_payload(); b["hourly_temps"] = [30.0] * 12; bad.append(b)
    b = _request_payload(); b["hourly_temp"] = b.pop("hourly_temps"); bad.append(b)
    b = _request_payload(); b["facilities"][0]["demand"] = 300.9; bad.append(b)
    b = _request_payload(); b["facilities"][0]["demand"] = "300"; bad.append(b)
    b = _request_payload(); b["facilities"][0]["lat"] = True; bad.append(b)
    b = _request_payload(); b["hub"] = "Atlantis"; bad.append(b)
    b = _request_payload(); del b["lots"]; bad.append(b)
    for payload in bad:
        with pytest.raises(RequestContractError):
            parse_plan_request(copy.deepcopy(payload))
    with pytest.raises(RequestContractError):
        parse_plan_request(["not", "an", "object"])


def test_request_contract_honours_coldbox_and_seed_everywhere():
    # Regression (0.4.0): CLI/worker dropped coldbox_k and seed; the one
    # parser now carries both, and absent temps keep the documented
    # flat-26C default while supplied temps are used exactly.
    from jalid.request import parse_plan_request
    req = parse_plan_request(_request_payload())
    assert req.vehicles[0].coldbox_k == 0.3 and req.seed == 11
    assert req.ambient_at(13) == 30.0
    payload = _request_payload(); del payload["hourly_temps"]
    assert parse_plan_request(payload).ambient_at(3) == 26.0
    payload = _request_payload(); payload["facilities"][0]["demand"] = 300.0
    assert parse_plan_request(payload).facilities[0].demand == 300


def test_worker_fails_bad_job_by_name_not_stuck_running(tmp_path):
    store = Store(tmp_path / "jobs.db")
    jid = store.enqueue("plan", {"hub": "Atlantis", "facilities": [],
                                 "lots": [], "vehicles": []})
    assert run_once(store) is True
    row = store.db.execute("SELECT status, result FROM jobs WHERE job_id=?",
                           (jid,)).fetchone()
    assert row[0] == "failed" and "unknown hub" in row[1]


def test_concurrent_workers_claim_each_job_once(tmp_path):
    # Regression (0.5.0): 10 threads draining 30 jobs on 0.4.0 claimed
    # 31 times with 4 thread errors (shared connection, non-atomic claim).
    import threading
    store = Store(tmp_path / "c.db")
    for i in range(30):
        store.enqueue("plan", {"n": i})
    claimed, errors = [], []

    def drain():
        try:
            while True:
                job = store.next_job()
                if not job:
                    return
                claimed.append(job["job_id"])
                assert store.finish_job(job["job_id"], {"ok": True}) is True
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=drain) for _ in range(10)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert errors == [] and sorted(claimed) == list(range(1, 31))


def test_terminal_job_states_are_immutable(tmp_path):
    store = Store(tmp_path / "t.db")
    j = store.enqueue("plan", {})
    store.next_job()
    assert store.fail_job(j, "boom") is True
    assert store.finish_job(j, {"plan_id": 99}) is False
    row = store.db.execute("SELECT status FROM jobs WHERE job_id=?",
                           (j,)).fetchone()
    assert row[0] == "failed"


def test_worker_survives_unexpected_planning_error(tmp_path, monkeypatch):
    # Regression (0.5.0): an unexpected planning error left the job
    # 'running' forever and killed run_forever.
    import jalid.worker as worker
    store = Store(tmp_path / "w.db")
    payload = _request_payload()
    jid = store.enqueue("plan", payload)
    monkeypatch.setattr(worker, "plan_jalid",
                        lambda *a, **k: (_ for _ in ()).throw(
                            RuntimeError("solver exploded")))
    assert worker.run_once(store) is True
    row = store.db.execute("SELECT status, result FROM jobs WHERE job_id=?",
                           (jid,)).fetchone()
    assert row[0] == "failed" and "solver exploded" in row[1]
