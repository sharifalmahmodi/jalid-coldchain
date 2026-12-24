# Changelog

## 0.3.0 — 2026-12-24

- Identity/input contract: `validate_inputs` refuses duplicate
  facility/lot/vehicle ids, empty ids, negative or non-finite
  demand/doses/capacity/expiry/thermal budget, out-of-range coordinates
  and non-positive coldbox_k, in JALID and both classical baselines;
  the API returns HTTP 400. Before, a duplicate lot_id silently
  discarded one lot record (400 of 800 doses planned) and negative
  demand / NaN coordinates were accepted and quietly dropped.
  Benchmark: `scripts/identity_benchmark.py`,
  `docs/identity-contract.json`. Valid days plan identically;
  headline benchmark unchanged.

## 0.2.0 — 2026-12-23
- Thermal fidelity fix: `degree_hours` now integrates Newton's law
  dT/dt = k(T_amb(t) - T) exactly per ambient segment (analytic step and
  8C-crossing integral). The pre-0.2.0 form applied the constant-ambient
  closed form at the instantaneous ambient, under-counting damage by
  0.60 degree-hours MAE and flipping survival classification on 3.5% of
  trip x budget cells over 56,700 trips on real hourly ambient
  (docs/thermal-fidelity.json, scripts/thermal_benchmark.py).
- Held-out benchmark re-run under corrected physics: JALID usable
  89.8% (was 90.7%), worst-band 78.6%; baselines moved similarly,
  ordering unchanged. 17 tests (2 new thermal regression tests).

## 0.1.0 — 2026-12-20
- First release: JALID joint lot/route/departure optimiser with multi-start
  portfolio and expected-objective local search; adapted Clarke–Wright and
  harmonic-hybrid temperature forecast; HTTP API + Arabic RTL console,
  worker queue, SQLite store with audit log, CLI, Python SDK, Arabic driver
  manifests, Docker Compose deployment.
- Benchmark on real OpenStreetMap Yemen facilities (4,009) and Open-Meteo
  hourly temperatures, held-out test seeds, with ablations. Simulation
  evidence only; no pilot yet.
