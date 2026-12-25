"""Python SDK client for the Jalid ColdChain API."""
from __future__ import annotations

import json
import urllib.request


class JalidClient:
    def __init__(self, base_url: str = "http://localhost:8471", token: str = ""):
        self.base = base_url.rstrip("/")
        self.token = token

    def _call(self, method: str, path: str, payload: dict | None = None):
        req = urllib.request.Request(
            self.base + path, method=method,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={"Content-Type": "application/json",
                     **({"Authorization": f"Bearer {self.token}"} if self.token else {})})
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read())

    def health(self):
        return self._call("GET", "/health")

    def stats(self):
        return self._call("GET", "/stats")

    def plan(self, hub: str, facilities: list, lots: list, vehicles: list,
             hourly_temps: list | None = None):
        payload = {"hub": hub, "facilities": facilities, "lots": lots,
                   "vehicles": vehicles}
        if hourly_temps is not None:  # absent = documented flat-26C default;
            payload["hourly_temps"] = hourly_temps  # null is refused (0.4.0)
        return self._call("POST", "/api/plan", payload)

    def get_plan(self, plan_id: int):
        return self._call("GET", f"/api/plans/{plan_id}")
