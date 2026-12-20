# Architecture

Jalid ColdChain is a multi-layer platform, not a single script. Every layer
has a real interface and is exercised by tests.

```
            ┌──────────────────────────────┐
  OSM ─────►│ network ingest (Overpass)    │  facilities, hubs, bands
  Open-Meteo│ forecast (harmonic + AR1)    │  24h ambient curve per hub
            └──────────────┬───────────────┘
                           ▼
            ┌──────────────────────────────┐
            │ planning core                │
            │  thermal model (degree-hours)│
            │  routing baselines + adapted │
            │  Clarke–Wright               │
            │  JALID joint allocator       │
            └──────────────┬───────────────┘
        ┌──────────────────┼───────────────────┐
        ▼                  ▼                   ▼
   HTTP API +        worker (queued      CLI + Python SDK
   Arabic console    planning jobs)      + Arabic manifests
        └──────────────────┼───────────────────┘
                           ▼
              SQLite store (facilities, lots,
              plans, jobs, audit log)
```

- **Deployment**: `docker compose up` runs API + worker with a shared volume;
  or `pip install .` and `jalid serve`. No external services, no API keys.
- **Persistence & migration**: SQLite schema created idempotently on start;
  plans/jobs/audit are append-only. Rollback = previous image + same volume
  (schema is additive-only by policy, see docs/operations-and-safety.md).
- **Auth**: bearer token via `JALID_API_TOKEN` for write endpoints; console
  and health/stats are read-only. Audit table records plan creation and jobs.
- **Observability**: `/health`, `/stats`, structured plan payloads, audit log.
- **Offline path**: `jalid plan request.json` and printable Arabic manifests
  need no network — the dispatch sheet is the product at the last mile.
