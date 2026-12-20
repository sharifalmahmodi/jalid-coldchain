# ADR 0001: Sit beside the LMIS, do not replace it

Context: Open mSupply/OpenLMIS already own stock records in 40+ countries;
rebuilding that layer would be years of work and a losing fight.
Decision: Jalid consumes facility/lot/vehicle lists and emits plans and
Arabic manifests only. Consequence: integration surface stays small and
auditable; adoption does not require migrating stock data.
