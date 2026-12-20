"""Facility-network ingest from OpenStreetMap (ODbL) Overpass exports."""
from __future__ import annotations

import json
from pathlib import Path

from .domain import haversine_km
from .simulator import HUBS, band_of

OVERPASS_QUERY = """[out:json][timeout:60];
area["name:en"="Yemen"]->.y;
(
 node["amenity"~"hospital|clinic|pharmacy|doctors"](area.y);
 way["amenity"~"hospital|clinic"](area.y);
);
out center tags;"""


def parse_overpass(path: str | Path) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    out = []
    for e in data.get("elements", []):
        lat = e.get("lat") or e.get("center", {}).get("lat")
        lon = e.get("lon") or e.get("center", {}).get("lon")
        tags = e.get("tags", {})
        if lat is None or "amenity" not in tags:
            continue
        out.append({"id": e["id"], "lat": lat, "lon": lon,
                    "kind": tags["amenity"], "name": tags.get("name", "")})
    return out


def network_summary(facilities: list[dict]) -> dict:
    by_kind: dict[str, int] = {}
    by_hub: dict[str, dict[str, int]] = {h: {"near": 0, "mid": 0, "far": 0,
                                             "beyond": 0} for h in HUBS}
    for f in facilities:
        by_kind[f["kind"]] = by_kind.get(f["kind"], 0) + 1
        hub = min(HUBS, key=lambda h: haversine_km(HUBS[h], (f["lat"], f["lon"])))
        d = haversine_km(HUBS[hub], (f["lat"], f["lon"]))
        by_hub[hub][band_of(d) if d <= 115 else "beyond"] += 1
    return {"facilities": len(facilities), "by_kind": by_kind, "by_hub_band": by_hub}
