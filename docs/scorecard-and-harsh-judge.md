# Scorecard (recalibrated) and harsh-judge review

The previous ladder saturated its 100-point scale (Siyaj 99 = Rujoo Learn 99),
so this cycle recalibrates anchors instead of inflating: a dimension now
scores near its cap only with field/pilot evidence or adoption, which no
project in the ladder has yet. Scores below are on the recalibrated scale;
Rujoo Learn re-scored on the same anchors is shown for comparison.

| Dimension (cap) | Jalid | Rujoo (recal.) | Evidence |
|---|---:|---:|---|
| Impact (20) | 18 | 17 | Vaccine wastage + fragile-network scale, named WHO sources; payer identified |
| Novelty (15) | 13 | 13 | Joint lot/route/departure formulation gap in searched sources; crowded LMIS/VRP field |
| Depth (20) | 18 | 17 | Ingest, forecast, thermal, planner, API, console, worker, store, SDK, CLI, compose, ADRs |
| Measurement (15) | 13 | 11 | Real facilities + real temperatures, validation/test seed split, ablations, forecast held-out year; still simulation |
| Production & safety (10) | 9 | 9 | Auth, audit, refusal reporting, offline manifests, CI matrix, clean-venv install |
| Presentation, adoption, livelihood, reach (10) | 8 | 8 | Arabic-first, beside-LMIS wedge, honest pricing model, no pilot yet |
| Acceptance impression (10) | 9 | 9 | One-sentence value, measured headline, limits stated up front |
| **Total** | **88** | **84** | Wins impact, depth, measurement; no dimension regressed |

On the old saturated scale this would have read ~99+; the recalibrated 88 is
the honest number and the new baseline to beat.

## Harsh judge

- *"Your demand, lots and delays are invented."* Modeled and disclosed;
  facilities and temperatures are real. The claim is comparative (same
  episodes, strong baselines, held-out seeds), not absolute field impact.
- *"Clarke–Wright adapted nearly matches you."* It is the strongest baseline
  and JALID still beats it on usable doses with fewer kilometres; the
  adaptation itself (survival lot matching) is part of this project's work
  and its neutral component (savings penalty) is reported, not hidden.
- *"Departure optimisation does nothing."* Measured small in this benchmark;
  kept because the mechanism matters when thermal budgets bind harder, and
  the ablation is published either way.
- *"No road network."* True: road factor over straight-line distance. OSM
  routing integration is roadmap, not claimed.
- *"Why would a ministry adopt this?"* It sits beside their LMIS, self-hosts,
  speaks Arabic at the driver sheet, and refuses doomed dispatches visibly.
  Adoption is unproven — that is what a pilot is for.
