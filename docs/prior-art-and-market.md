# Prior art, suffering scale, and market

## Suffering scale (named sources, searched 2026-12-20)

- WHO's 2005 vaccine-wastage guidance reports "over 50% vaccine wastage around
  the world" (all causes, including open-vial discard; UNEP's 2020 summary
  renders it "up to 50% … lack of temperature control and the logistics to
  support an unbroken cold-chain"). The figure is old and composite — it is
  cited here as an upper-bound signal, not a precise current rate.
- WHO's 2019 wastage concept note: closed-vial wastage is due primarily to
  ineffective temperature control, monitoring and stock management during
  storage and transportation — exactly the dispatch layer Jalid optimises.
- WHO HeRAMS Yemen summary update (August 2025) mapped 5,696 health service
  delivery units; roughly 3,264 fully functioning, 1,913 partially, 238
  non-functioning. Supply must reach a dispersed, fragile facility network.
- About five billion vaccine doses are administered annually worldwide
  (IQVIA cold-chain white paper); UNICEF-procured vaccines reach roughly 45%
  of the world's under-five children (UNICEF Supply Division, via secondary
  summary). Even single-digit wastage points are hundreds of millions of doses.

## Prior art and the gap

- **Open mSupply** (mSupply Foundation): open-source eLMIS in 40+ LMICs —
  procurement, warehousing, distribution records, cold-chain monitoring,
  offline-first sync. A record/alert system; searched material shows no joint
  lot-to-route thermal/expiry/closure optimiser.
- **OpenLMIS**: open-source LMIS with vaccine module — requisitions, stock,
  cold-chain equipment inventory, temperature-device integration. Same layer:
  visibility, not dispatch optimisation.
- **Logistimo** and commercial LMIS/VRP tools: forecasting, inventory, and
  distance/cost route optimisation; no vaccine degree-hour budget or lot
  expiry in the routing objective in searched material.
- **OR-Tools / generic VRP solvers**: strong distance/capacity/time-window
  optimisation; the thermal-survival objective, lot matching and equity floor
  would have to be built on top — that formulation is JALID's contribution.
- **Cold-chain AI literature** (2024–2026 reviews found): IoT sensing,
  excursion prediction, shelf-life estimation — monitoring, not allocation
  under closure uncertainty for low-connectivity dispatch.

Gap claimed only within these searched sources: an open, Arabic-first,
self-hostable dispatch optimiser coupling real facility networks and ambient
temperature with passive cold-box survival, short-dated lot expiry, stochastic
road delay and a worst-band equity floor. Jalid is designed to sit **beside**
an LMIS (it consumes facility/lot/vehicle lists and emits plans/manifests),
not to replace one.

## Buyer, payer, pricing (honest, no fake revenue)

- **User**: governorate/district EPI cold-chain officers and NGO logistics
  coordinators planning daily/weekly dispatch.
- **Payer**: ministries of health, UNICEF/WHO country programmes, and
  humanitarian NGOs already funding LMIS deployments and cold-chain equipment.
- **Alternatives and prices**: Open mSupply/OpenLMIS are free software but
  implementation/support contracts are the real cost; commercial route
  optimisers charge per-vehicle SaaS fees and assume connectivity and
  addresses that fragile networks lack. Jalid's wedge is the optimisation
  layer those systems do not provide, self-hosted, Arabic-first, offline
  manifests.
- **Revenue model (proposed, unproven)**: free MIT core; paid implementation,
  training, data-onboarding (facility network + temperature feeds), and
  support contracts. Fallback: hosted planning service per governorate.
  No customers, revenue or pilots are claimed — none exist yet.
- **Objections**: "Our LMIS already does logistics" (it records; Jalid
  decides), "parameters are modeled" (true — calibration with real dispatch
  outcomes is the pilot), "drivers won't follow plans" (Arabic paper
  manifests, departure times, refusal list with reasons).
