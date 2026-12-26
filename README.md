# Jalid ColdChain — جليد

**Cold-chain dispatch that prices every route in usable doses, not kilometres.**
Jalid plans vaccine/medicine delivery for fragile health networks: which
facility rides which vehicle, in which order, carrying which short-dated lot,
departing at which hour — when a dose only counts if it arrives before its lot
expires *and* before the passive cold box accumulates too many degree-hours
above 8 °C, on roads that close without warning.

![Arabic dispatch manifest from a real plan](docs/screenshots/01-arabic-manifest.png)

## Measured result (simulation benchmark, held-out seeds)

On 48 dispatch days built from **4,009 real OpenStreetMap health facilities in
Yemen** and **real Open-Meteo hourly temperatures** (6 hub cities), with
modeled demand/lots/fleet/road-closure delays (disclosed in
[docs/benchmarks.md](docs/benchmarks.md)):

| Policy | Usable doses | Worst-band coverage | km/day |
|---|---:|---:|---:|
| Nearest-neighbour + FEFO | 85.9% | 60.8% | 1353 |
| Clarke–Wright (1964, plain) | 82.4% | 70.7% | 1435 |
| Clarke–Wright, thermally adapted | 87.2% | 76.1% | 1435 |
| **JALID (this project)** | **89.8%** | **78.6%** | **1447** |

![Benchmark table](docs/screenshots/02-benchmark.png)

Thermal-model fidelity (0.2.0): degree-hours are now integrated with the
exact Newton-law solution per ambient segment. The pre-0.2.0 approximation
(instantaneous ambient in the constant-ambient closed form) under-counted
damage by 0.60 degree-hours MAE and flipped survival classification on
3.5% of trip x budget cells across 56,700 trips on real hourly ambient
([docs/thermal-fidelity.json](docs/thermal-fidelity.json),
`scripts/thermal_benchmark.py`). The table above is re-run under the
corrected physics (JALID 90.7% -> 89.8%; ordering unchanged).

Identity/input contract (0.3.0): duplicate facility/lot/vehicle ids and
negative or non-finite quantities are now refused by name instead of
planning silently on collapsed records — a duplicate lot_id previously
discarded one lot record (400 of 800 doses planned in the benchmark);
the API returns HTTP 400. Valid days plan identically, so the table
above is unchanged ([docs/identity-contract.json](docs/identity-contract.json),
`scripts/identity_benchmark.py`).

Request contract (0.4.0): API, CLI and worker now share one strict
plan-request parser. Before, the CLI and worker silently dropped
`coldbox_k` and `seed`, fractional/string/boolean quantities were coerced,
empty or typo'd `hourly_temps` defaulted to 26 °C, and NaN temperatures
made thermal damage accumulate to zero — a heat-refused 16-stop day planned
1,600 doses instead of the honest 1,400. Uninterpretable requests are now
refused by name (HTTP 400 / CLI exit 3 / worker job failed with reason);
valid payloads plan identically, so the table above is unchanged
([docs/request-contract.json](docs/request-contract.json),
`scripts/request_contract_benchmark.py`).

Job/HTTP integrity (0.5.0): job claiming is now atomic and terminal
states immutable. Before, 10 threads draining 30 queued jobs claimed 31
times with 4 thread errors (shared SQLite connection, select-then-update
claim), a failed job could be overwritten to done (and vice versa), an
unexpected planning error left a job `running` forever, and with
`JALID_API_TOKEN` set, `GET /stats` and `GET /api/plans/<id>` still
answered unauthenticated while query strings 404'd and a 6MB body was
accepted. Now: 30/30 unique claims, 0 errors, terminal states refuse
overwrite, worker fails unexpected errors by name, token guards stats/
plans (health/console stay public), query routing works, 5MB body cap
(413), constant-time token compare, security headers. 26 tests; headline
table above unchanged, declared not re-run
([docs/job-integrity.json](docs/job-integrity.json),
`scripts/job_integrity_benchmark.py`).

![Job integrity](docs/screenshots/07-job-integrity.png)

![Request contract](docs/screenshots/06-request-contract.png)
![Identity contract](docs/screenshots/05-identity-contract.png)
![Thermal fidelity](docs/screenshots/04-thermal-fidelity.png)
![Real facility network and planned routes](docs/screenshots/03-network-routes.png)

Day-ahead temperature forecast (the curve the thermal model integrates):
harmonic-hybrid MAE **0.835 °C** vs persistence 0.873 °C vs
climatology 2.521 °C across six cities, 2024 held out.

This is simulation evidence, not field proof. No pilot, customers or revenue
are claimed. Calibration with real dispatch outcomes is the next step.

## Why this problem

WHO has reported vaccine wastage at a scale where closed-vial losses —
temperature control, monitoring and stock management in storage and transport —
destroy a large share of doses before they reach a child. In Yemen, WHO's
HeRAMS mapping (Aug 2025) counted 5,696 health service delivery units, only
about 3,264 fully functioning. LMIS platforms (Open mSupply, OpenLMIS) record
stock and monitor equipment; distance-based route optimisers minimise
kilometres. Neither decides the dispatch under thermal decay, lot expiry and
closure uncertainty with an equity floor for remote facilities. Jalid sits
beside the LMIS and makes that decision. Sources and prior-art analysis:
[docs/prior-art-and-market.md](docs/prior-art-and-market.md).

## The JALID algorithm

**JALID — Joint Allocation of Lots under Ice-decay and Deadlines**, designed
from scratch for this project by Sharif Ahmed Mohammed Musaed AL-MAHMODI
(AI-assisted implementation, disclosed below). Scenario-averaged marginal-gain
insertion over (facility, route, position, lot), where gain is the *net*
change in expected usable doses — inserting a stop degrades later stops, and
that harm is charged to the insertion — plus departure-hour optimisation
against the temperature curve, expected-objective local search, global lot
re-matching, refusal of doomed dispatches, a worst-band equity weight, and a
multi-start portfolio over classical skeletons. Formulation, complexity, edge
cases, provenance table (ready-made vs adapted vs from-scratch) and ablation
results: [docs/algorithms.md](docs/algorithms.md).

## System

A multi-layer platform, not a script: network ingest (OpenStreetMap),
temperature forecasting, thermal model, planning core, HTTP API with Arabic
RTL operations console, queued worker, SQLite store with audit log, CLI,
Python SDK, printable Arabic driver manifests, Docker Compose deployment.
Architecture: [docs/architecture.md](docs/architecture.md). Operations and
safety boundaries: [docs/operations-and-safety.md](docs/operations-and-safety.md).

## Quick start

```bash
pip install .
jalid demo --hub Aden          # synthetic demo day, Arabic manifest
jalid serve --port 8471        # API + console at /console
# or: docker compose up --build
python examples/plan_day.py
```

Reproduce the benchmark (fetches OSM + Open-Meteo data, tunes on validation
seeds, reports held-out test seeds):

```bash
PYTHONPATH=src python scripts/fetch_data.py --workdir ../jalid-work
PYTHONPATH=src python scripts/train.py --workdir ../jalid-work
```

## Documentation

[Algorithms](docs/algorithms.md) · [Benchmarks](docs/benchmarks.md) ·
[Architecture](docs/architecture.md) ·
[Prior art & market](docs/prior-art-and-market.md) ·
[Operations & safety](docs/operations-and-safety.md) ·
[CLI/API reference](docs/cli-reference.md) · [FAQ](docs/faq.md) ·
[Scorecard & harsh-judge review](docs/scorecard-and-harsh-judge.md) ·
[ADRs](docs/adr/)

## Honest limits

- Demand, lot mix, fleet, road factor/speed, closure-delay distribution and
  cold-box parameters are modeled defaults, not measurements. A pilot with
  temperature loggers and dispatch outcomes must calibrate them.
- Straight-line distance × road factor stands in for a road network; no
  turn-by-turn routing, traffic, or security routing.
- Single dispatch day per plan; no multi-day inventory optimisation yet.
- Decision support only: a cold-chain officer approves every plan, and VVM /
  national EPI discard rules always win.

## Disclosure

Built with AI assistance under Sharif's direction; the JALID algorithm design,
problem formulation and evaluation protocol are his project, presented here
with measured evidence and stated limits. Facility data © OpenStreetMap
contributors (ODbL); temperatures from Open-Meteo. MIT license.
