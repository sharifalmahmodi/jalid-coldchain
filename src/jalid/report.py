"""Plan serialisation, Arabic driver manifests and dispatch sheets."""
from __future__ import annotations

from .domain import Plan
from .routing import route_arrivals, route_km


def plan_to_dict(plan: Plan) -> dict:
    routes = []
    for route in plan.routes:
        arrivals = route_arrivals(plan.depot, route)
        routes.append({
            "vehicle": route.vehicle.vid,
            "depart_hour": round(route.depart_hour, 2),
            "load_doses": route.load,
            "km": round(route_km(plan.depot, route), 1),
            "stops": [{
                "facility_id": s.facility.fid, "name": s.facility.name,
                "kind": s.facility.kind, "band": s.facility.band,
                "arrival_hour": round(a, 2),
                "allocations": [{"lot": lid, "doses": d}
                                for lid, d in s.allocations],
            } for s, a in zip(route.stops, arrivals)],
        })
    return {"hub": plan.depot_name, "routes": routes,
            "unassigned": plan.unassigned,
            "planned_doses": plan.planned_doses()}


def _clock(hour: float) -> str:
    h = int(hour) % 24
    m = int(round((hour - int(hour)) * 60)) % 60
    return f"{h:02d}:{m:02d}"


KIND_AR = {"hospital": "مستشفى", "clinic": "مركز صحي",
           "pharmacy": "صيدلية", "doctors": "عيادة"}
HUB_AR = {"Sanaa": "صنعاء", "Ibb": "إب", "Taiz": "تعز",
          "Hodeidah": "الحديدة", "Aden": "عدن", "Mukalla": "المكلا"}


def arabic_manifest(plan: Plan) -> str:
    """Printable Arabic dispatch sheet for drivers/coordinators (offline use)."""
    lines = [f"قائمة توزيع سلسلة التبريد — محور {HUB_AR.get(plan.depot_name, plan.depot_name)}",
             "=" * 52]
    for route in plan.routes:
        arrivals = route_arrivals(plan.depot, route)
        lines.append(f"\nالمركبة {route.vehicle.vid} | الانطلاق {_clock(route.depart_hour)}"
                     f" | الحمولة {route.load} جرعة | {route_km(plan.depot, route):.0f} كم")
        lines.append("-" * 52)
        for i, (s, a) in enumerate(zip(route.stops, arrivals), 1):
            lots = "، ".join(f"{lid}: {d}" for lid, d in s.allocations)
            lines.append(f"{i}. {_clock(a)} — {s.facility.name or s.facility.kind}"
                         f" ({KIND_AR.get(s.facility.kind, s.facility.kind)}) | {lots}")
    if plan.unassigned:
        lines.append(f"\nمنشآت لم تُسند اليوم ({len(plan.unassigned)}): "
                     "تُرحَّل لليوم التالي أو تُخدم بمركبة إضافية.")
    lines.append("\nتنبيه: لا تفتح صندوق التبريد إلا عند التسليم، وسجّل وقت الوصول الفعلي.")
    return "\n".join(lines)
