"""Load numbers: planning latency vs network size; API throughput."""
from __future__ import annotations

import json
import random
import threading
import time
import urllib.request
from pathlib import Path

from jalid.domain import Facility, Lot, Vehicle, haversine_km
from jalid.jalid import plan_jalid
from jalid.network import parse_overpass
from jalid.server import make_handler
from jalid.simulator import HUBS, band_of, make_episode
from jalid.store import Store
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    work = ROOT.parent / "jalid-work"
    facilities = parse_overpass(work / "facilities.json")
    temps = json.loads((work / "temp_sanaa.json").read_text())[
        "hourly"]["temperature_2m"]
    days = [temps[i:i + 24] for i in range(0, len(temps) - 23, 24)]
    out = {}
    for n in (20, 40, 80):
        times = []
        for seed in range(3):
            ep = make_episode("Sanaa", facilities, days, seed=seed,
                              n_facilities=n)
            t0 = time.time()
            plan_jalid(ep.depot, "Sanaa", ep.facilities, ep.lots, ep.vehicles,
                       ep.ambient_at)
            times.append(time.time() - t0)
        out[f"plan_seconds_n{n}"] = round(sum(times) / len(times), 2)
        print(n, out[f"plan_seconds_n{n}"])
    # API throughput on /health + /stats (planning excluded, measured above)
    store = Store(":memory:")
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(store))
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    t0, count = time.time(), 0
    while time.time() - t0 < 3:
        urllib.request.urlopen(f"http://127.0.0.1:{port}/stats", timeout=5).read()
        count += 1
    out["api_stats_req_per_sec"] = round(count / (time.time() - t0))
    server.shutdown()
    print(out)
    (ROOT / "docs/load.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
