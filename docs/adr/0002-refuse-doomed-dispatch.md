# ADR 0002: Refuse doomed dispatches explicitly

Context: distance optimisers happily load short-dated lots onto long hot
routes; the doses spoil and the vehicle capacity is wasted.
Decision: JALID will not insert a stop whose expected survival fraction is
below a threshold, and unassigned facilities are always reported with the
plan. Consequence: planned doses can look lower while usable doses rise;
coordinators see the refusal list and can act on it.
