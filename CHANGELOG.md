# Changelog

## 0.5.0 — 2026-12-26

- Job/HTTP integrity: atomic job claiming under a store lock (10 threads
  draining 30 jobs: 31 claims + 4 errors before, 30/30 unique + 0 after),
  terminal done/failed states immutable, worker fails unexpected planning
  errors by name instead of leaving jobs `running`, `JALID_API_TOKEN` now
  guards `/stats` and `/api/plans/<id>` (was POST-only), query-string
  routing, 5MB body cap (413), constant-time token compare, security
  headers. Benchmark: `scripts/job_integrity_benchmark.py`,
  `docs/job-integrity.json` (legacy measured live on 0.4.0). Headline
  planning benchmark unchanged; integrity only.

## 0.4.0 — 2026-12-25

- Request contract: one strict parser (`jalid.request.parse_plan_request`)
  for API, CLI and worker. Before, each door parsed the dispatch-day JSON
  itself: CLI/worker silently dropped `coldbox_k` and `seed` (same payload,
  different plan), fractional/string/boolean quantities were coerced,
  empty or typo'd `hourly_temps` silently defaulted to 26 °C, short temp
  lists and unknown hubs crashed unnamed, and NaN temperatures made
  degree-hours accumulate nothing — a heat-refused 16-stop day planned
  1,600 doses instead of 1,400. Now every uninterpretable request is
  refused by name (API HTTP 400, CLI exit 3, worker job `failed` with the
  reason instead of stuck `running`); valid payloads plan identically.
  Benchmark: `scripts/request_contract_benchmark.py`,
  `docs/request-contract.json` (legacy = labelled 0.3.0 reproduction).
  Headline benchmark/model unchanged; parser only.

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
