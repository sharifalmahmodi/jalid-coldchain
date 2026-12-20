"""Plan one dispatch day with the SDK objects directly."""
from jalid import Facility, Lot, Vehicle, plan_jalid
from jalid.report import arabic_manifest

DEPOT = (12.7855, 45.0187)  # Aden
facilities = [
    Facility("H1", "مستشفى الجمهورية", "hospital", 12.79, 45.03, 1200, "near"),
    Facility("C1", "مركز صحي خور مكسر", "clinic", 12.83, 45.05, 400, "near"),
    Facility("C2", "وحدة صحية ريفية", "clinic", 13.05, 44.85, 350, "mid"),
    Facility("C3", "مركز صحي بعيد", "clinic", 13.35, 44.55, 300, "far"),
]
lots = [Lot("short-dated", 900, 11.0, 3.0), Lot("routine", 3000, 500.0, 8.0)]
vehicles = [Vehicle("V1", 3000), Vehicle("V2", 3000)]
temps = [28 + 6 * max(0.0, 1 - abs(h - 14) / 8) for h in range(24)]

plan = plan_jalid(DEPOT, "Aden", facilities, lots, vehicles,
                  lambda h: temps[int(h) % 24])
print(arabic_manifest(plan))
