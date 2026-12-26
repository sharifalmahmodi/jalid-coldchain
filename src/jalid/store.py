"""SQLite persistence for facilities, lots, plans and audit events."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS facilities(
  fid TEXT PRIMARY KEY, name TEXT, kind TEXT, lat REAL, lon REAL, hub TEXT);
CREATE TABLE IF NOT EXISTS lots(
  lot_id TEXT PRIMARY KEY, doses INTEGER, expiry_hours REAL,
  thermal_budget REAL, product TEXT);
CREATE TABLE IF NOT EXISTS plans(
  plan_id INTEGER PRIMARY KEY AUTOINCREMENT, hub TEXT, created_at REAL,
  payload TEXT, expected_usable REAL);
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, actor TEXT, action TEXT,
  detail TEXT);
CREATE TABLE IF NOT EXISTS jobs(
  job_id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, payload TEXT,
  status TEXT DEFAULT 'queued', result TEXT);
"""


def _serialised(fn):
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return fn(self, *args, **kwargs)
    return wrapper


class Store:
    def __init__(self, path: str | Path = "jalid.db"):
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        # One shared connection: serialise every operation (0.5.0). Before,
        # threaded workers interleaved statements on it (SystemError /
        # duplicate claims measured in docs/job-integrity.json).
        self._lock = threading.RLock()
        with self._lock:
            self.db.executescript(SCHEMA)

    @_serialised
    def audit(self, actor: str, action: str, detail: str = "") -> None:
        self.db.execute("INSERT INTO audit(ts,actor,action,detail) VALUES(?,?,?,?)",
                        (time.time(), actor, action, detail))
        self.db.commit()

    @_serialised
    def upsert_facilities(self, facilities: list[dict], hub: str) -> int:
        self.db.executemany(
            "INSERT OR REPLACE INTO facilities VALUES(?,?,?,?,?,?)",
            [(str(f["id"]), f.get("name", ""), f["kind"], f["lat"], f["lon"], hub)
             for f in facilities])
        self.db.commit()
        return len(facilities)

    @_serialised
    def facilities(self, hub: str | None = None) -> list[dict]:
        q = "SELECT fid,name,kind,lat,lon,hub FROM facilities"
        rows = self.db.execute(q + (" WHERE hub=?" if hub else ""),
                               (hub,) if hub else ()).fetchall()
        return [dict(zip(("id", "name", "kind", "lat", "lon", "hub"), r))
                for r in rows]

    @_serialised
    def save_plan(self, hub: str, payload: dict, expected_usable: float) -> int:
        cur = self.db.execute(
            "INSERT INTO plans(hub,created_at,payload,expected_usable) VALUES(?,?,?,?)",
            (hub, time.time(), json.dumps(payload, ensure_ascii=False),
             expected_usable))
        self.db.commit()
        return int(cur.lastrowid)

    @_serialised
    def get_plan(self, plan_id: int) -> dict | None:
        row = self.db.execute("SELECT payload FROM plans WHERE plan_id=?",
                              (plan_id,)).fetchone()
        return json.loads(row[0]) if row else None

    @_serialised
    def enqueue(self, kind: str, payload: dict) -> int:
        cur = self.db.execute("INSERT INTO jobs(kind,payload) VALUES(?,?)",
                              (kind, json.dumps(payload, ensure_ascii=False)))
        self.db.commit()
        return int(cur.lastrowid)

    @_serialised
    def next_job(self) -> dict | None:
        row = self.db.execute(
            "SELECT job_id,kind,payload FROM jobs WHERE status='queued' "
            "ORDER BY job_id LIMIT 1").fetchone()
        if not row:
            return None
        cur = self.db.execute(
            "UPDATE jobs SET status='running' WHERE job_id=? AND status='queued'",
            (row[0],))
        self.db.commit()
        if cur.rowcount != 1:  # another worker claimed it first
            return self.next_job()
        return {"job_id": row[0], "kind": row[1], "payload": json.loads(row[2])}

    @_serialised
    def finish_job(self, job_id: int, result: dict) -> bool:
        # Terminal states are immutable (0.5.0): only a running job finishes.
        cur = self.db.execute(
            "UPDATE jobs SET status='done', result=? WHERE job_id=? AND status='running'",
            (json.dumps(result, ensure_ascii=False), job_id))
        self.db.commit()
        return cur.rowcount == 1

    @_serialised
    def fail_job(self, job_id: int, error: str) -> bool:
        cur = self.db.execute(
            "UPDATE jobs SET status='failed', result=? WHERE job_id=? AND status='running'",
            (json.dumps({"error": error}, ensure_ascii=False), job_id))
        self.db.commit()
        return cur.rowcount == 1

    @_serialised
    def stats(self) -> dict:
        def count(t):
            return self.db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        return {"facilities": count("facilities"), "plans": count("plans"),
                "jobs": count("jobs"), "audit_events": count("audit")}
