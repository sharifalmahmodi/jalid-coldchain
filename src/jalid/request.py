"""One strict plan-request contract for API, CLI and worker (0.4.0).

Before 0.4.0 each entry point parsed the dispatch-day JSON itself, with
divergences: the API honoured ``coldbox_k`` and ``seed`` while the CLI and
worker silently dropped both, so the same payload planned differently
depending on the door it came through. All three coerced with
``int()``/``float()``/``str()`` — fractional demand truncated, string
numbers and booleans accepted — and ``hourly_temps`` was trusted blindly:
an empty list or a typo'd key silently defaulted to 26 °C, a list shorter
than 24 crashed with ``IndexError``, and NaN temperatures made
``degree_hours`` accumulate no damage at all, so a heat-doomed dispatch
looked thermally perfect. Unknown hubs and missing keys crashed with
unnamed ``KeyError``/``TypeError`` before ``validate_inputs`` ever ran,
and a worker crash left its job ``running`` forever.

``parse_plan_request`` is now the single parser. It refuses, by name,
anything it cannot interpret exactly; it never truncates, coerces strings,
or invents defaults for fields that were supplied. The only default is a
documented one: ``hourly_temps`` absent entirely means a flat 26 °C day.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .domain import (Facility, InputContractError, Lot, Vehicle,
                     haversine_km, validate_inputs)
from .simulator import HUBS, band_of

DEFAULT_TEMP_C = 26.0
TEMP_RANGE_C = (-60.0, 60.0)
_TOP_KEYS = {"hub", "facilities", "lots", "vehicles", "hourly_temps", "seed"}
_FACILITY_KEYS = {"id", "name", "kind", "lat", "lon", "demand"}
_LOT_KEYS = {"lot_id", "doses", "expiry_hours", "thermal_budget", "product"}
_VEHICLE_KEYS = {"vid", "capacity", "coldbox_k"}


class RequestContractError(InputContractError):
    """Raised when a plan request cannot be interpreted exactly."""


@dataclass
class ParsedRequest:
    hub: str
    depot: tuple[float, float]
    facilities: list[Facility]
    lots: list[Lot]
    vehicles: list[Vehicle]
    hourly_temps: list[float]
    seed: int

    def ambient_at(self, hour: float) -> float:
        return self.hourly_temps[int(hour) % 24]


def _fail(msg: str):
    raise RequestContractError(msg)


def _check_keys(obj, allowed: set, required: set, label: str) -> None:
    if not isinstance(obj, dict):
        _fail(f"{label} must be an object, got {type(obj).__name__}")
    unknown = sorted(set(obj) - allowed)
    if unknown:
        _fail(f"{label} has unknown key(s) {unknown}; allowed: {sorted(allowed)}")
    missing = sorted(required - set(obj))
    if missing:
        _fail(f"{label} is missing required key(s) {missing}")


def _real(value, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value):
        _fail(f"{label} must be a finite number, got {value!r}")
    return float(value)


def _count(value, label: str) -> int:
    """Whole doses only: an integral float (500.0) is exact, 500.9 is not
    truncated to 500 — it is refused."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or not math.isfinite(value) or int(value) != value:
        _fail(f"{label} must be a whole number, got {value!r}")
    return int(value)


def _text(value, label: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str) or (not allow_empty and not value.strip()):
        _fail(f"{label} must be a {'string' if allow_empty else 'non-empty string'}, "
              f"got {value!r}")
    return value


def _items(body: dict, key: str) -> list:
    value = body[key]
    if not isinstance(value, list):
        _fail(f"{key} must be a list, got {type(value).__name__}")
    return value


def parse_plan_request(body) -> ParsedRequest:
    """Parse and validate one dispatch-day request exactly, or refuse."""
    _check_keys(body, _TOP_KEYS, {"facilities", "lots", "vehicles"}, "request")
    hub = body.get("hub", "Sanaa")
    if not isinstance(hub, str) or hub not in HUBS:
        _fail(f"unknown hub {hub!r}; known hubs: {sorted(HUBS)}")
    depot = HUBS[hub]

    facilities = []
    for i, f in enumerate(_items(body, "facilities")):
        label = f"facilities[{i}]"
        _check_keys(f, _FACILITY_KEYS, {"id", "kind", "lat", "lon", "demand"}, label)
        lat = _real(f["lat"], f"{label}.lat")
        lon = _real(f["lon"], f"{label}.lon")
        facilities.append(Facility(
            fid=_text(f["id"], f"{label}.id"),
            name=_text(f.get("name", ""), f"{label}.name", allow_empty=True),
            kind=_text(f["kind"], f"{label}.kind"),
            lat=lat, lon=lon,
            demand=_count(f["demand"], f"{label}.demand"),
            band=band_of(haversine_km(depot, (lat, lon)))))

    lots = []
    for i, lot in enumerate(_items(body, "lots")):
        label = f"lots[{i}]"
        _check_keys(lot, _LOT_KEYS,
                    {"lot_id", "doses", "expiry_hours", "thermal_budget"}, label)
        lots.append(Lot(
            lot_id=_text(lot["lot_id"], f"{label}.lot_id"),
            doses=_count(lot["doses"], f"{label}.doses"),
            expiry_hours=_real(lot["expiry_hours"], f"{label}.expiry_hours"),
            thermal_budget=_real(lot["thermal_budget"],
                                 f"{label}.thermal_budget"),
            product=_text(lot.get("product", "vaccine-2-8c"),
                          f"{label}.product")))

    vehicles = []
    for i, v in enumerate(_items(body, "vehicles")):
        label = f"vehicles[{i}]"
        _check_keys(v, _VEHICLE_KEYS, {"vid", "capacity"}, label)
        vehicles.append(Vehicle(
            vid=_text(v["vid"], f"{label}.vid"),
            capacity=_count(v["capacity"], f"{label}.capacity"),
            coldbox_k=_real(v.get("coldbox_k", 0.045), f"{label}.coldbox_k")))

    if "hourly_temps" in body:
        temps_raw = body["hourly_temps"]
        if not isinstance(temps_raw, list) or len(temps_raw) != 24:
            _fail("hourly_temps must be a list of exactly 24 hourly values, "
                  f"got {temps_raw!r}" if not isinstance(temps_raw, list)
                  else f"hourly_temps must have exactly 24 values, "
                       f"got {len(temps_raw)}")
        temps = []
        for h, t in enumerate(temps_raw):
            t = _real(t, f"hourly_temps[{h}]")
            if not TEMP_RANGE_C[0] <= t <= TEMP_RANGE_C[1]:
                _fail(f"hourly_temps[{h}]={t} outside plausible range "
                      f"{TEMP_RANGE_C} C")
            temps.append(t)
    else:
        temps = [DEFAULT_TEMP_C] * 24

    seed = _count(body.get("seed", 7), "seed")
    validate_inputs(facilities, lots, vehicles)
    return ParsedRequest(hub, depot, facilities, lots, vehicles, temps, seed)
