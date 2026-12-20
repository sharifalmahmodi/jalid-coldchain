# Benchmarks

## Protocol

- **Real inputs**: 4,009 Yemen health facilities from OpenStreetMap (ODbL,
  Overpass export 2026-12-20; 2,641 clinics, 566 hospitals, 753 pharmacies,
  49 doctors) and Open-Meteo archive hourly temperatures 2023–2024
  (Asia/Aden) for Sanaa, Ibb, Taiz, Hodeidah, Aden, Mukalla.
- **Modeled inputs (disclosed)**: demand by facility type, lot supply/expiry/
  thermal-budget mix, fleet (6 vehicles), road factor 1.35, speed 34 km/h,
  closure-delay distribution, cold-box parameters (6 h ice hold, warming
  coefficient 0.035–0.055/h, degree-hour budgets 1.5–10).
- **Episodes**: 40 facilities per dispatch day, stratified near/mid/far from
  the hub; supply 88–105% of demand; 30% of lots short-dated (expire 7–30 h).
- **Tuning**: validation seeds 100–103 chose CW thermal beta
  (5.0) and JALID lambda_km
  (0.35). **Test**: held-out seeds 200–207,
  6 hubs × 8 seeds × 3 realised delay draws = 144 evaluations per policy.
- This is a simulation benchmark. No field/pilot claim is made.

## Held-out test results (mean per dispatch day)

| Policy | Usable | Worst-band | km | Spoiled (thermal) | Expired | Unassigned |
|---|---:|---:|---:|---:|---:|---:|
| Nearest-neighbour + FEFO | 86.2% | 60.9% | 1353 | 195 | 1036 | 3.0 |
| Clarke–Wright plain (1964) | 83.5% | 72.0% | 1435 | 694 | 1503 | 1.6 |
| Clarke–Wright thermally adapted | 87.9% | 77.6% | 1435 | 597 | 653 | 1.6 |
| **JALID** | 90.7% | 80.3% | 1450 | 622 | 218 | 2.1 |
| JALID − equity weight | 91.1% | 74.8% | 1383 | 502 | 251 | 2.4 |
| JALID − uncertainty scenarios | 90.4% | 80.8% | 1456 | 681 | 255 | 2.1 |
| JALID − departure optimisation | 89.2% | 79.4% | 1481 | 725 | 303 | 2.2 |
| JALID with survival lot matching (ablation) | 89.1% | 80.2% | 1441 | 807 | 384 | 2.4 |

Reading the ablations honestly: the equity weight trades a small amount of
usable doses for worst-band coverage; uncertainty scenarios and departure
optimisation each carry usable doses. Survival lot matching inside JALID
measured worse than FEFO lot discipline on validation seeds and is reported
as an ablation; it is retained in the adapted Clarke–Wright baseline, where
it clearly helps against plain Clarke–Wright. The adapted Clarke–Wright gain over plain comes from
survival lot matching and the route-duration cap; the thermal savings penalty
was measured neutral across beta ∈ {5, 15, 40} on validation seeds (identical
merges) and is kept documented rather than claimed.

## Temperature forecast (day-ahead, 2024 held out, MAE °C)

| Method | Mean MAE |
|---|---:|
| Harmonic + AR(1) | 1.212 |
| **Harmonic-hybrid (adapted)** | **0.835** |
| Persistence (yesterday) | 0.873 |
| Climatology | 2.521 |

Per-city values and validation tuning are in `evaluation.json`. The plain
harmonic model loses to persistence; the hybrid (harmonic curve + decayed
yesterday-anomaly shape, rho tuned per city on late-2023 validation) beats it.

## Load

Planning latency and API throughput: `load.json`
({"plan_seconds_n20": 0.93, "plan_seconds_n40": 2.49, "plan_seconds_n80": 5.42, "api_stats_req_per_sec": 1242}). Planning is a once-per-dispatch-day computation;
seconds per plan at 40–80 facilities is operationally irrelevant next to
driver hours, and the API serves stored plans/manifests.
