"""Request-contract benchmark (0.4.0).

Legacy columns are an in-script reproduction of the 0.3.0 parsing lines
(server/cli/worker each coerced with int()/float()/str(); CLI and worker
dropped coldbox_k and seed), labelled as a reproduction. Fixed columns run
the shipped jalid.request.parse_plan_request used by all three doors.
"""
from __future__ import annotations

import copy
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from jalid.domain import Facility, Lot, Vehicle, haversine_km
from jalid.jalid import JalidConfig, plan_jalid
from jalid.report import plan_to_dict
from jalid.request import RequestContractError, parse_plan_request
from jalid.simulator import HUBS, band_of


def base_payload() -> dict:
    # One far facility, heat-sensitive short lot: at 45 C the dispatch is
    # refused as doomed; at a mild/default temperature it is planned.
    return {
        "hub": "Sanaa",
        "facilities": [
            {"id": "F-far", "name": "Far clinic", "kind": "clinic",
             "lat": 15.3694 + 0.85, "lon": 44.1910, "demand": 400},
            {"id": "F-near", "name": "Near clinic", "kind": "clinic",
             "lat": 15.42, "lon": 44.24, "demand": 300},
        ],
        "lots": [{"lot_id": "L1", "doses": 2000, "expiry_hours": 72.0,
                  "thermal_budget": 0.5}],
        "vehicles": [{"vid": "V1", "capacity": 1500, "coldbox_k": 0.045}],
        "hourly_temps": [45.0] * 24,
        "seed": 7,
    }


def legacy_parse(body, door: str):
    """0.3.0 parsing, reproduced: server honoured coldbox_k/seed,
    CLI and worker dropped both."""
    hub = body.get("hub", "Sanaa")
    depot = HUBS[hub]
    facilities = [Facility(str(f["id"]), f.get("name", ""), f["kind"],
                           f["lat"], f["lon"], int(f["demand"]),
                           band_of(haversine_km(depot, (f["lat"], f["lon"]))))
                  for f in body["facilities"]]
    lots = [Lot(l["lot_id"], int(l["doses"]), float(l["expiry_hours"]),
                float(l["thermal_budget"])) for l in body["lots"]]
    if door == "server":
        vehicles = [Vehicle(v["vid"], int(v["capacity"]),
                            float(v.get("coldbox_k", 0.045)))
                    for v in body["vehicles"]]
        seed = int(body.get("seed", 7))
    else:
        vehicles = [Vehicle(v["vid"], int(v["capacity"]))
                    for v in body["vehicles"]]
        seed = 7
    temps = body.get("hourly_temps") or [26.0] * 24
    return hub, depot, facilities, lots, vehicles, temps, seed


def legacy_plan(body, door="server"):
    hub, depot, facs, lots, vehs, temps, seed = legacy_parse(body, door)
    plan = plan_jalid(depot, hub, facs, lots, vehs,
                      lambda h: temps[int(h) % 24], JalidConfig(seed=seed))
    return plan_to_dict(plan)


def fixed_plan(body):
    req = parse_plan_request(body)
    plan = plan_jalid(req.depot, req.hub, req.facilities, req.lots,
                      req.vehicles, req.ambient_at, JalidConfig(seed=req.seed))
    return plan_to_dict(plan)


def mutations():
    def mut(name, fn):
        body = base_payload()
        fn(body)
        return name, body
    return [
        mut("nan_temps", lambda b: b.update(hourly_temps=[math.nan] * 24)),
        mut("empty_temps_default", lambda b: b.update(hourly_temps=[])),
        mut("typo_temps_key", lambda b: (b.pop("hourly_temps"),
                                         b.update(hourly_temp=[45.0] * 24))),
        mut("short_temps_12", lambda b: b.update(hourly_temps=[45.0] * 12)),
        mut("string_temp", lambda b: b.update(hourly_temps=["45"] * 24)),
        mut("implausible_temp_450", lambda b: b.update(hourly_temps=[450.0] * 24)),
        mut("fractional_demand", lambda b: b["facilities"][0].update(demand=400.9)),
        mut("string_demand", lambda b: b["facilities"][0].update(demand="400")),
        mut("bool_demand", lambda b: b["facilities"][0].update(demand=True)),
        mut("fractional_doses", lambda b: b["lots"][0].update(doses=2000.9)),
        mut("string_expiry", lambda b: b["lots"][0].update(expiry_hours="72")),
        mut("bool_thermal_budget", lambda b: b["lots"][0].update(thermal_budget=True)),
        mut("int_facility_id", lambda b: b["facilities"][0].update(id=5)),
        mut("string_lat", lambda b: b["facilities"][0].update(lat="16.2")),
        mut("bool_lat", lambda b: b["facilities"][0].update(lat=True)),
        mut("unknown_hub", lambda b: b.update(hub="Atlantis")),
        mut("missing_lots", lambda b: b.pop("lots")),
        mut("typo_facility_key", lambda b: b["facilities"][0].update(demnad=400)),
        mut("fractional_capacity", lambda b: b["vehicles"][0].update(capacity=1500.9)),
        mut("string_seed", lambda b: b.update(seed="7")),
        mut("facilities_not_list", lambda b: b.update(facilities={"id": "F1"})),
        mut("body_not_object", lambda b: None),
    ]


def main() -> int:
    base = base_payload()
    control_legacy = legacy_plan(copy.deepcopy(base), "server")
    control_fixed = fixed_plan(copy.deepcopy(base))
    rows, silent, crashes, refused = [], 0, 0, 0
    for name, body in mutations():
        if name == "body_not_object":
            body = ["not", "an", "object"]
        try:
            plan = legacy_plan(copy.deepcopy(body), "server")
            legacy = f"accepted planned={plan['planned_doses']} unassigned={plan['unassigned']}"
            silent += 1
        except Exception as exc:  # noqa: BLE001 - measuring legacy crashes
            legacy = f"crash {type(exc).__name__}: {exc}"
            crashes += 1
        try:
            fixed_plan(copy.deepcopy(body))
            fixed = "ACCEPTED (unexpected)"
        except RequestContractError as exc:
            fixed = f"refused: {exc}"
            refused += 1
        rows.append({"mutation": name, "legacy_0_3_0_reproduction": legacy,
                     "fixed_0_4_0": fixed})

    # Safety/divergence payload: 16-stop day whose last stops arrive after
    # the 6h ice hold in a leaky box (coldbox_k=0.3) at 45 C with a 0.5
    # degree-hour budget — the honest plan refuses 2 stops.
    leaky = {
        "hub": "Sanaa",
        "facilities": [{"id": f"F{i}", "name": f"C{i}", "kind": "clinic",
                        "lat": 15.3694 + 0.55 + 0.004 * i,
                        "lon": 44.1910 + 0.004 * i, "demand": 100}
                       for i in range(16)],
        "lots": [{"lot_id": "L1", "doses": 5000, "expiry_hours": 72.0,
                  "thermal_budget": 0.5}],
        "vehicles": [{"vid": "V1", "capacity": 2000, "coldbox_k": 0.3}],
        "hourly_temps": [45.0] * 24, "seed": 7}
    nan_body = copy.deepcopy(leaky)
    nan_body["hourly_temps"] = [math.nan] * 24
    nan_legacy = legacy_plan(copy.deepcopy(nan_body), "server")
    hot_legacy = legacy_plan(copy.deepcopy(leaky), "server")
    server_leaky = hot_legacy
    cli_leaky = legacy_plan(copy.deepcopy(leaky), "cli")
    fixed_leaky = fixed_plan(copy.deepcopy(leaky))

    result = {
        "benchmark": "jalid request-contract 0.4.0",
        "legacy": "in-script reproduction of 0.3.0 server/cli/worker parsing lines",
        "mutations": rows,
        "summary": {
            "mutations_total": len(rows),
            "legacy_silently_accepted": silent,
            "legacy_unnamed_crashes": crashes,
            "fixed_refused_by_name": refused,
            "control_valid_payload_identical": control_legacy == control_fixed,
            "control_planned_doses": control_fixed["planned_doses"],
            "control_unassigned": control_fixed["unassigned"],
            "nan_temps_legacy_planned_doses": nan_legacy["planned_doses"],
            "hot45_legacy_planned_doses": hot_legacy["planned_doses"],
            "nan_temps_flip_doomed_to_planned":
                nan_legacy["planned_doses"] > hot_legacy["planned_doses"],
            "coldbox_divergence_legacy_server_planned": server_leaky["planned_doses"],
            "coldbox_divergence_legacy_cli_planned": cli_leaky["planned_doses"],
            "coldbox_fixed_planned_all_doors": fixed_leaky["planned_doses"],
            "coldbox_fixed_matches_server": fixed_leaky == server_leaky,
        },
    }
    out = Path(__file__).resolve().parent.parent / "docs" / "request-contract.json"
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    s = result["summary"]
    print("Jalid request-contract benchmark (legacy = 0.3.0 reproduction)")
    for r in rows:
        print(f"  {r['mutation']:<26} legacy: {r['legacy_0_3_0_reproduction']}")
        print(f"  {'':<26} fixed : {r['fixed_0_4_0']}")
    print(json.dumps(s, indent=2))
    ok = (silent >= 10 and crashes >= 3 and refused == len(rows)
          and s["control_valid_payload_identical"]
          and s["nan_temps_flip_doomed_to_planned"]
          and server_leaky != cli_leaky and s["coldbox_fixed_matches_server"])
    print("BARS B1-B5:", "ALL TRIPPED/PASSED" if ok else "NOT ALL MET - see summary")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
