# Changelog

## 0.1.0 — 2026-12-20
- First release: JALID joint lot/route/departure optimiser with multi-start
  portfolio and expected-objective local search; adapted Clarke–Wright and
  harmonic-hybrid temperature forecast; HTTP API + Arabic RTL console,
  worker queue, SQLite store with audit log, CLI, Python SDK, Arabic driver
  manifests, Docker Compose deployment.
- Benchmark on real OpenStreetMap Yemen facilities (4,009) and Open-Meteo
  hourly temperatures, held-out test seeds, with ablations. Simulation
  evidence only; no pilot yet.
