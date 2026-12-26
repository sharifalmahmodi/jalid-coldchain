"""Job/HTTP integrity benchmark (0.5.0).

Legacy column was measured live on unmodified 0.4.0 on 2026-12-26
(10 threads draining 30 jobs; token set; 6MB body) and is embedded below.
The fixed column re-runs the identical probe against current code.
Headline planning benchmark is unchanged and not re-run.
"""
import json, os, sys, tempfile, threading, urllib.error, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from jalid.store import Store  # noqa: E402

LEGACY = {
    "claims_total": 31, "claims_unique": 30, "error_count": 4,
    "fail_then_finish_status": "done", "done_then_fail_status": "failed",
    "stats_no_token": 200, "plan_no_token": 200, "health_query": 404,
    "stats_query_token": 404, "big_body_status": 202,
    "headers": {"X-Content-Type-Options": None, "X-Frame-Options": None,
                "Referrer-Policy": None},
}


def probe():
    out = {}
    with tempfile.TemporaryDirectory() as td:
        store = Store(os.path.join(td, "t.db"))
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
                    store.finish_job(job["job_id"], {"ok": True})
            except Exception as e:  # noqa: BLE001
                errors.append(f"{type(e).__name__}: {e}")

        ts = [threading.Thread(target=drain) for _ in range(10)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        out["claims_total"] = len(claimed)
        out["claims_unique"] = len(set(claimed))
        out["error_count"] = len(errors)
        j = store.enqueue("plan", {})
        store.next_job(); store.fail_job(j, "boom")
        store.finish_job(j, {"plan_id": 99})
        out["fail_then_finish_status"] = store.db.execute(
            "SELECT status FROM jobs WHERE job_id=?", (j,)).fetchone()[0]
        j2 = store.enqueue("plan", {})
        store.next_job(); store.finish_job(j2, {"plan_id": 1})
        store.fail_job(j2, "late")
        out["done_then_fail_status"] = store.db.execute(
            "SELECT status FROM jobs WHERE job_id=?", (j2,)).fetchone()[0]
        os.environ["JALID_API_TOKEN"] = "probe-token"
        from http.server import ThreadingHTTPServer
        from jalid.server import make_handler
        store.save_plan("Sanaa", {"planned_doses": 1}, 1)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(store))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"

        def req(method, path, data=None, token=False):
            r = urllib.request.Request(
                base + path, method=method, data=data,
                headers={"Content-Type": "application/json",
                         **({"Authorization": "Bearer probe-token"}
                            if token else {})})
            try:
                with urllib.request.urlopen(r, timeout=15) as resp:
                    return resp.status, dict(resp.headers)
            except urllib.error.HTTPError as e:
                return e.code, dict(e.headers)

        out["stats_no_token"] = req("GET", "/stats")[0]
        out["plan_no_token"] = req("GET", "/api/plans/1")[0]
        out["health_query"] = req("GET", "/health?x=1")[0]
        out["stats_query_token"] = req("GET", "/stats?x=1", token=True)[0]
        big = json.dumps({"kind": "plan", "pad": "x" * 6_000_000}).encode()
        out["big_body_status"] = req("POST", "/api/jobs", big, token=True)[0]
        hdrs = req("GET", "/health")[1]
        out["headers"] = {k: hdrs.get(k) for k in
                          ("X-Content-Type-Options", "X-Frame-Options",
                           "Referrer-Policy")}
        srv.shutdown()
    return out


if __name__ == "__main__":
    fixed = probe()
    result = {"benchmark": "jalid job-integrity 0.5.0",
              "legacy_0.4.0_measured_live": LEGACY, "fixed": fixed,
              "headline_planning_benchmark": "unchanged, not re-run"}
    print(json.dumps(result, indent=2))
    assert fixed["claims_total"] == fixed["claims_unique"] == 30
    assert fixed["error_count"] == 0
    assert fixed["fail_then_finish_status"] == "failed"
    assert fixed["done_then_fail_status"] == "done"
    assert fixed["stats_no_token"] == fixed["plan_no_token"] == 401
    assert fixed["health_query"] == fixed["stats_query_token"] == 200
    assert fixed["big_body_status"] == 413
