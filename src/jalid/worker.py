"""Background worker: processes queued planning jobs from the store."""
from __future__ import annotations

import time

from .domain import InputContractError
from .jalid import JalidConfig, plan_jalid
from .report import plan_to_dict
from .request import parse_plan_request
from .store import Store


def run_once(store: Store) -> bool:
    job = store.next_job()
    if not job:
        return False
    payload = job["payload"]
    if isinstance(payload, dict):
        payload = {k: v for k, v in payload.items() if k != "kind"}
    try:
        if job["kind"] != "plan":
            raise InputContractError(f"unknown job kind {job['kind']!r}")
        req = parse_plan_request(payload)
    except InputContractError as exc:
        # A refused request fails its job by name; before 0.4.0 a parse
        # crash killed the worker and left the job 'running' forever.
        store.fail_job(job["job_id"], str(exc))
        store.audit("worker", "job_failed", f"job={job['job_id']} error={exc}")
        return True
    try:
        plan = plan_jalid(req.depot, req.hub, req.facilities, req.lots,
                          req.vehicles, req.ambient_at,
                          JalidConfig(seed=req.seed))
        pid = store.save_plan(req.hub, plan_to_dict(plan), plan.planned_doses())
    except Exception as exc:  # 0.5.0: never leave a job 'running' forever
        store.fail_job(job["job_id"], f"{type(exc).__name__}: {exc}")
        store.audit("worker", "job_failed", f"job={job['job_id']} error={exc}")
        return True
    store.finish_job(job["job_id"], {"plan_id": pid})
    store.audit("worker", "job_done", f"job={job['job_id']} plan={pid}")
    return True


def run_forever(db: str = "jalid.db", poll_seconds: float = 2.0) -> None:
    store = Store(db)
    while True:
        if not run_once(store):
            time.sleep(poll_seconds)
