"""Background worker: processes queued planning jobs from the store."""
from __future__ import annotations

import time

from .domain import Facility, Lot, Vehicle, haversine_km
from .jalid import plan_jalid
from .report import plan_to_dict
from .simulator import HUBS, band_of
from .store import Store


def run_once(store: Store) -> bool:
    job = store.next_job()
    if not job:
        return False
    body = job["payload"]
    hub = body.get("hub", "Sanaa")
    depot = HUBS[hub]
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
    pid = store.save_plan(hub, plan_to_dict(plan), plan.planned_doses())
    store.finish_job(job["job_id"], {"plan_id": pid})
    store.audit("worker", "job_done", f"job={job['job_id']} plan={pid}")
    return True


def run_forever(db: str = "jalid.db", poll_seconds: float = 2.0) -> None:
    store = Store(db)
    while True:
        if not run_once(store):
            time.sleep(poll_seconds)
