# FAQ

**Is this a replacement for Open mSupply / OpenLMIS?**
No. Those record stock and monitor equipment. Jalid consumes facility, lot and
vehicle lists and decides the dispatch: order, lot assignment, departure hour.
It is designed to sit beside an LMIS.

**Why not just use OR-Tools?**
OR-Tools optimises distance/capacity/time windows well. It has no notion of a
dose that becomes worthless after its lot expires or its cold box accumulates
too many degree-hours, no lot-to-route matching, and no equity floor for
remote facilities. That joint formulation is JALID.

**Are the benchmark numbers field results?**
No. Facilities (OpenStreetMap) and temperatures (Open-Meteo) are real;
demand, lots, fleet, road delays and cold-box parameters are modeled and
disclosed. It is a simulation benchmark against strong baselines on held-out
seeds — the next step is a pilot with real dispatch outcomes.

**Why does JALID sometimes leave facilities unassigned?**
Because dispatching doses that will predictably expire or spoil wastes vehicle
capacity and cold-box space. Refusals are listed so a coordinator can add a
vehicle, split the day, or serve them first tomorrow.

**Does it need internet?**
No. Planning, CLI and Arabic manifests work fully offline. Data fetch scripts
are separate and optional.
