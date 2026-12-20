"""Command-line interface: jalid demo|plan|serve|worker|network."""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

from .jalid import plan_jalid
from .network import network_summary, parse_overpass
from .report import arabic_manifest, plan_to_dict
from .simulator import HUBS, evaluate, make_episode


def _demo(hub: str, seed: int) -> int:
    """Self-contained demo on a small synthetic day (labelled as such)."""
    rng = random.Random(seed)
    depot = HUBS[hub]
    facilities = []
    from .domain import Facility, Lot, Vehicle
    from .simulator import band_of
    from .domain import haversine_km
    for i in range(24):
        lat = depot[0] + rng.uniform(-0.7, 0.7)
        lon = depot[1] + rng.uniform(-0.7, 0.7)
        kind = rng.choice(["hospital", "clinic", "clinic", "pharmacy"])
        facilities.append(Facility(f"F{i}", f"منشأة {i}", kind, lat, lon,
                                   rng.randint(150, 900),
                                   band_of(haversine_km(depot, (lat, lon)))))
    lots = [Lot("L-short", 2500, 14.0, 3.0), Lot("L-mid", 5000, 120.0, 6.0),
            Lot("L-long", 6000, 720.0, 10.0)]
    vehicles = [Vehicle(f"V{j}", 5500) for j in range(4)]
    temps = [24 + 7 * max(0.0, 1 - abs(h - 14) / 8) for h in range(24)]
    plan = plan_jalid(depot, hub, facilities, lots, vehicles,
                      lambda h: temps[int(h) % 24])
    print(arabic_manifest(plan))
    print("\n[demo day is synthetic; benchmark numbers come from real "
          "OSM facilities + Open-Meteo temperatures]")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="jalid", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo"); d.add_argument("--hub", default="Sanaa")
    d.add_argument("--seed", type=int, default=42)
    n = sub.add_parser("network"); n.add_argument("overpass_json")
    s = sub.add_parser("serve"); s.add_argument("--port", type=int, default=8471)
    s.add_argument("--db", default="jalid.db")
    w = sub.add_parser("worker"); w.add_argument("--db", default="jalid.db")
    p = sub.add_parser("plan"); p.add_argument("request_json")
    args = ap.parse_args(argv)
    if args.cmd == "demo":
        return _demo(args.hub, args.seed)
    if args.cmd == "network":
        print(json.dumps(network_summary(parse_overpass(args.overpass_json)),
                         ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "serve":
        from .server import serve
        serve(port=args.port, db=args.db)
        return 0
    if args.cmd == "worker":
        from .worker import run_forever
        run_forever(args.db)
        return 0
    if args.cmd == "plan":
        from .domain import Facility, Lot, Vehicle, haversine_km
        from .simulator import band_of
        body = json.loads(Path(args.request_json).read_text(encoding="utf-8"))
        hub = body.get("hub", "Sanaa"); depot = HUBS[hub]
        facilities = [Facility(str(f["id"]), f.get("name", ""), f["kind"],
                               f["lat"], f["lon"], int(f["demand"]),
                               band_of(haversine_km(depot, (f["lat"], f["lon"]))))
                      for f in body["facilities"]]
        lots = [Lot(l["lot_id"], int(l["doses"]), float(l["expiry_hours"]),
                    float(l["thermal_budget"])) for l in body["lots"]]
        vehicles = [Vehicle(v["vid"], int(v["capacity"])) for v in body["vehicles"]]
        temps = body.get("hourly_temps") or [26.0] * 24
        plan = plan_jalid(depot, hub, facilities, lots, vehicles,
                          lambda h: temps[int(h) % 24])
        print(json.dumps(plan_to_dict(plan), ensure_ascii=False, indent=2))
        print(arabic_manifest(plan), file=sys.stderr)
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
