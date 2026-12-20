# Operations and safety

## Run it
- Docker: `docker compose up --build` → console at http://localhost:8471/console
- Local: `pip install . && jalid serve --port 8471` and `jalid worker` in a
  second shell for queued jobs.
- Set `JALID_API_TOKEN` before exposing the API beyond localhost; write
  endpoints require `Authorization: Bearer <token>`.

## Safety boundaries (read before real use)
- Jalid is decision support. A cold-chain officer approves every plan;
  refused/unassigned facilities are listed explicitly, never silently dropped.
- Thermal parameters (ice hold 6 h, warming coefficient, per-lot degree-hour
  budgets), demand, road factor/speed and closure-delay distributions are
  **modeled defaults**, not measurements from your boxes, roads or programme.
  Calibrate with temperature-logger and dispatch-outcome data before
  operational reliance; the benchmark is simulation evidence, not field proof.
- Do not use plans to override national EPI policy, VVM discard rules, or
  manufacturer stability guidance. If a vial's VVM says discard, discard.
- No patient data is handled. Facility names/locations come from
  OpenStreetMap (ODbL) or your own lists.

## Data handling
- SQLite file holds facilities, lots, plans, jobs, audit. Back it up like any
  operational database. Schema changes are additive-only; rollback is running
  the previous release against the same file.
- Temperature and facility inputs are public/open data; your demand/lot data
  never leaves the deployment (no telemetry, no external calls at runtime).

## Failure behaviour
- Planning is deterministic for a fixed seed; invalid requests fail with
  HTTP 4xx and no partial plan is stored. Worker jobs are queued in SQLite
  and survive restarts; a crashed job stays `running` for manual inspection
  rather than being silently retried into a duplicate dispatch.
