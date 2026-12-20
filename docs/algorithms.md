# Algorithms: provenance, adaptation, and the original JALID

## Provenance table

| Component | Source | What changed here |
|---|---|---|
| Clarke–Wright savings routing | Clarke & Wright (1964), ready-made | **Adapted**: route-duration cap and survival-matched lot assignment (FEFO among lots that survive the stop) instead of pure FEFO; a thermal savings penalty was also implemented and measured **neutral** on validation seeds (identical merges for beta in {5,15,40}) — reported, not claimed. Before/after in docs/benchmarks.md. |
| 2-opt | Croes (1958), ready-made as-is | Applied to baseline/adapted routes unchanged. |
| Nearest-neighbour + FEFO | Common dispatch practice | Baseline only, unchanged. |
| Harmonic regression + AR(1) | Classical time-series, ready-made | **Adapted**: per-hub diurnal phase/amplitude; issued as the full 24 h curve the thermal model integrates; AR(1) residual carry-over decays across the day. Before/after vs persistence/climatology below. |
| Newtonian cold-box warming + degree-hours | Physics / VVM practice | Parameterised model (ice hold, warming coefficient, per-lot degree-hour budget); parameters disclosed, not measured from a specific box. |
| Mean kinetic temperature | Haynes (1971), ready-made as-is | Reporting only. |
| **JALID** | **From scratch, Sharif Ahmed Mohammed Musaed AL-MAHMODI** | See below. AI-assisted implementation, disclosed in README. |

## The unsolved sub-problem JALID targets

Distance-based VRP solvers optimise kilometres; LMIS platforms (Open mSupply,
OpenLMIS) record stock and monitor cold-chain equipment. Neither formulates
the dispatch decision that actually destroys doses in fragile networks:
**jointly** choosing facility order, vehicle, **which short-dated lot rides
which route**, and **departure hour**, when a dose counts only if it arrives
before lot expiry *and* before the passive cold box accumulates its
degree-hour budget, under stochastic road-closure delay, with an equity floor
so remote facilities are not systematically starved. Within the sources
searched for this project (docs/prior-art-and-market.md) that joint formulation
is the documented gap; no world-first claim is made beyond those sources.

## JALID formulation

Maximise expected usable doses − λ·km, expectation over delay scenarios
(lognormal leg-time multiplier + closure events), subject to vehicle capacity,
route-duration cap, lot supply, and a minimum expected-survival fraction per
dispatch (refuse doomed dispatches). Equity enters as a dynamic weight:
facilities in distance bands whose planned coverage lags the overall coverage
receive a gain multiplier `1 + α·max(0, overall − band + 0.15)`.

Construction is greedy marginal-gain insertion over (facility, route,
position, lot) where gain is the **net** change in the route's expected usable
doses — inserting a stop degrades later stops' survival, and that degradation
is charged to the insertion. Then: per-route departure-hour optimisation on a
03:30–10:00 grid, relocate local search between routes, global lot
re-matching (kept only if expected usable improves), and a second-chance
insertion pass for refused facilities.

Complexity per insertion round: O(F·R·P·L·S) for F facilities, R routes,
P positions, L ≤ 4 candidate lots, S scenarios, with survival memoised on
rounded arrival hour and degree-hour integration early-exiting at the lot
budget. Measured planning latency is in docs/benchmarks.md.

Edge cases: a facility no lot can reach before expiry/within budget is left
unassigned and reported (never silently dropped); zero supply or zero vehicles
yield an empty plan with all facilities unassigned; ties break deterministically
by insertion order; the planner is deterministic for a fixed seed.

## Defence summary (for Sharif)

"I built JALID because the binding constraint in our cold chain is not
distance — it is time-at-temperature and expiry under roads that close. A
short-dated lot sent on a long hot route is wasted even if the route is short
in kilometres. JALID prices every insertion by expected usable doses across
closure scenarios, charges it for the harm it does to stops already on the
route, matches lots to routes by survival, chooses departure hour against the
temperature curve, and protects remote facilities with an equity weight. The
ablations show which parts carry the gain."
