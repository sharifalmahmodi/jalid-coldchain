"""Thermal-model fidelity benchmark (0.2.0).

Compares the pre-0.2.0 degree-hours approximation (constant-ambient closed
form evaluated at the instantaneous ambient) against the exact Newton-law
integrator now shipped, on real Open-Meteo hourly ambient for the six hubs
(every 7th day, 2023-2024). Writes docs/thermal-fidelity.json.

Usage: python scripts/thermal_benchmark.py [--workdir ../jalid-work]
"""
from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

from jalid.thermal import box_temperature, degree_hours

ROOT = Path(__file__).resolve().parent.parent
HUBS = ("sanaa", "ibb", "taiz", "hodeidah", "aden", "mukalla")


def degree_hours_pre_020(arrival, depart, ambient_at, k, step=0.5):
    """The retired approximation, kept only to measure its error."""
    total, t = 0.0, depart
    while t < arrival:
        h = min(step, arrival - t)
        mid = t + h / 2
        tb = box_temperature(mid - depart, ambient_at(mid % 24), k)
        total += max(0.0, tb - 8.0) * h
        t += h
    return total


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default=str(ROOT.parent / "jalid-work"))
    work = Path(ap.parse_args().workdir)
    errs, flips, cells = [], 0, 0
    by_departure: dict[int, list[float]] = {}
    for hub in HUBS:
        series = json.loads((work / f"temp_{hub}.json").read_text())[
            "hourly"]["temperature_2m"]
        days = [series[i:i + 24] for i in range(0, len(series) - 23, 24)][::7]
        for day in days:
            amb = lambda h, d=day: d[int(h) % 24]
            for dep in (4, 6, 8, 10, 12, 14):
                for dur in (7, 9, 11, 13, 16):
                    for k in (0.035, 0.045, 0.055):
                        old = degree_hours_pre_020(dep + dur, dep, amb, k)
                        exact = degree_hours(dep + dur, dep, amb, k)
                        errs.append(old - exact)
                        by_departure.setdefault(dep, []).append(old - exact)
                        for budget in (1.5, 3.0, 6.0, 10.0):
                            cells += 1
                            flips += (old <= budget) != (exact <= budget)
    abs_errs = sorted(abs(e) for e in errs)
    out = {
        "protocol": "Open-Meteo hourly ambient 2023-2024, six hubs, every "
                    "7th day; departures 4-14h, durations 7-16h, "
                    "k in {0.035,0.045,0.055}, budgets {1.5,3,6,10}",
        "trips": len(errs),
        "pre_020_vs_exact": {
            "mean_signed_degree_hours": round(statistics.mean(errs), 4),
            "mae_degree_hours": round(statistics.mean(abs_errs), 4),
            "p95_abs_degree_hours": round(abs_errs[int(0.95 * len(abs_errs))], 4),
            "max_abs_degree_hours": round(abs_errs[-1], 4),
            "survival_flip_rate_pct": round(100 * flips / cells, 3),
            "mean_signed_by_departure_hour": {
                str(d): round(statistics.mean(v), 3)
                for d, v in sorted(by_departure.items())},
        },
        "shipped_020": "exact per-segment Newton-law integrator; matches "
                       "the analytic reference on this grid to <1e-9 "
                       "degree-hours and the constant-ambient closed form "
                       "exactly (tests/test_jalid.py)",
    }
    (ROOT / "docs/thermal-fidelity.json").write_text(
        json.dumps(out, indent=1) + "\n")
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
