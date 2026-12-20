"""Use the HTTP API via the SDK (server: jalid serve)."""
from jalid.client import JalidClient

client = JalidClient("http://localhost:8471")
print(client.health())
result = client.plan(
    hub="Aden",
    facilities=[{"id": "H1", "name": "Hospital", "kind": "hospital",
                 "lat": 12.79, "lon": 45.03, "demand": 900}],
    lots=[{"lot_id": "L1", "doses": 2000, "expiry_hours": 200,
           "thermal_budget": 8}],
    vehicles=[{"vid": "V1", "capacity": 3000}],
    hourly_temps=[30.0] * 24)
print(result["manifest_ar"])
