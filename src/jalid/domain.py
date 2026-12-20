"""Core domain types for Jalid ColdChain dispatch planning."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

EARTH_R_KM = 6371.0088
ROAD_FACTOR = 1.35          # straight-line -> road distance (modeled, disclosed)
SPEED_KMH = 34.0            # rural/mountain average (modeled, disclosed)
SERVICE_MIN = 18.0
MAX_ROUTE_HOURS = 10.5   # driver day + cold-box planning limit          # unloading + paperwork per stop


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp = math.radians(b[0] - a[0])
    dl = math.radians(b[1] - a[1])
    x = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_R_KM * math.asin(math.sqrt(x))


def road_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    return haversine_km(a, b) * ROAD_FACTOR


@dataclass
class Facility:
    fid: str
    name: str
    kind: str               # hospital | clinic | pharmacy | doctors
    lat: float
    lon: float
    demand: int = 0         # doses requested this dispatch day
    band: str = "near"      # distance band from depot: near|mid|far

    @property
    def pos(self) -> tuple[float, float]:
        return (self.lat, self.lon)


@dataclass
class Lot:
    lot_id: str
    doses: int
    expiry_hours: float     # hours from dispatch-day 00:00 until expiry
    thermal_budget: float   # allowed degree-hours above 8C before discard (VVM-style)
    product: str = "vaccine-2-8c"


@dataclass
class Vehicle:
    vid: str
    capacity: int           # doses
    coldbox_k: float = 0.045  # Newtonian warming coefficient /hour toward ambient


@dataclass
class Stop:
    facility: Facility
    allocations: list[tuple[str, int]] = field(default_factory=list)

    @property
    def doses(self) -> int:
        return sum(d for _, d in self.allocations)

    @property
    def lot_id(self) -> str:
        return self.allocations[0][0] if self.allocations else ""


@dataclass
class Route:
    vehicle: Vehicle
    depart_hour: float
    stops: list[Stop] = field(default_factory=list)

    @property
    def load(self) -> int:
        return sum(s.doses for s in self.stops)


@dataclass
class Plan:
    depot: tuple[float, float]
    depot_name: str
    routes: list[Route] = field(default_factory=list)
    unassigned: list[str] = field(default_factory=list)

    def planned_doses(self) -> int:
        return sum(r.load for r in self.routes)
