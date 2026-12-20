# ADR 0003: Simulation benchmark, labelled as such

Context: no pilot partner or dispatch-outcome dataset is available yet.
Decision: benchmark on real facility locations and real ambient temperatures
with modeled demand/lots/delays, tune on validation seeds, report held-out
test seeds, and label every number as simulation. Consequence: claims stay
honest; calibration with field data is the explicit next step, not a footnote.
