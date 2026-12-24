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


class InputContractError(ValueError):
    """Raised when a dispatch day violates the identity/input contract."""


def validate_inputs(facilities, lots, vehicles) -> None:
    """Refuse ambiguous or impossible dispatch days instead of planning
    silently on collapsed records (0.3.0).

    Facilities, lots and vehicles are keyed by id throughout the planner;
    before 0.3.0 a duplicate lot_id silently discarded one lot record
    (400 of 800 doses planned in the identity benchmark) and duplicate
    facility ids made stops/unassigned ambiguous. Negative demand and
    non-finite coordinates were accepted and quietly dropped. IDs must be
    non-empty and unique; quantities finite and non-negative; coordinates
    in range. Zero demand/doses/capacity remain legal (reported unassigned
    or unused, never invented).
    """
    def check_ids(items, attr, label):
        seen = set()
        for it in items:
            ident = getattr(it, attr)
            if not isinstance(ident, str) or not ident.strip():
                raise InputContractError(f"{label} id must be a non-empty string")
            if ident in seen:
                raise InputContractError(f"duplicate {label} id: {ident!r}")
            seen.add(ident)

    def finite_nonneg(value, label):
        if isinstance(value, bool) or not isinstance(value, (int, float)) \
                or not math.isfinite(value) or value < 0:
            raise InputContractError(f"{label} must be finite and >= 0, got {value!r}")

    check_ids(facilities, "fid", "facility")
    check_ids(lots, "lot_id", "lot")
    check_ids(vehicles, "vid", "vehicle")
    for f in facilities:
        if not (isinstance(f.lat, (int, float)) and math.isfinite(f.lat)
                and -90 <= f.lat <= 90):
            raise InputContractError(f"facility {f.fid!r} lat out of range: {f.lat!r}")
        if not (isinstance(f.lon, (int, float)) and math.isfinite(f.lon)
                and -180 <= f.lon <= 180):
            raise InputContractError(f"facility {f.fid!r} lon out of range: {f.lon!r}")
        finite_nonneg(f.demand, f"facility {f.fid!r} demand")
    for lot in lots:
        finite_nonneg(lot.doses, f"lot {lot.lot_id!r} doses")
        finite_nonneg(lot.expiry_hours, f"lot {lot.lot_id!r} expiry_hours")
        finite_nonneg(lot.thermal_budget, f"lot {lot.lot_id!r} thermal_budget")
    for v in vehicles:
        finite_nonneg(v.capacity, f"vehicle {v.vid!r} capacity")
        if not (isinstance(v.coldbox_k, (int, float))
                and math.isfinite(v.coldbox_k) and v.coldbox_k > 0):
            raise InputContractError(
                f"vehicle {v.vid!r} coldbox_k must be finite and > 0, got {v.coldbox_k!r}")
