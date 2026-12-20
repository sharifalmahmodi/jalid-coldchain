"""Fetch real inputs: OSM Yemen health facilities (ODbL) + Open-Meteo hourly
temperature archive for the six hub cities. Writes to --workdir (not bundled
in the repo beyond derived summaries)."""
from __future__ import annotations

import argparse
import json
import urllib.parse
import urllib.request
from pathlib import Path

from jalid.network import OVERPASS_QUERY
from jalid.simulator import HUBS


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", default="../jalid-work")
    args = ap.parse_args()
    work = Path(args.workdir)
    work.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(
        "https://overpass-api.de/api/interpreter",
        data=urllib.parse.urlencode({"data": OVERPASS_QUERY}).encode(),
        headers={"User-Agent": "jalid-coldchain/0.1 (research)"})
    with urllib.request.urlopen(req, timeout=180) as resp:
        (work / "facilities.json").write_bytes(resp.read())
    for hub, (lat, lon) in HUBS.items():
        url = ("https://archive-api.open-meteo.com/v1/archive"
               f"?latitude={lat}&longitude={lon}&start_date=2023-01-01"
               "&end_date=2024-12-31&hourly=temperature_2m"
               "&timezone=Asia%2FAden")
        with urllib.request.urlopen(url, timeout=120) as resp:
            data = resp.read()
        (work / f"temp_{hub.lower()}.json").write_bytes(data)
        print(hub, len(data))
    fac = json.loads((work / "facilities.json").read_text())
    print("facilities elements:", len(fac["elements"]))


if __name__ == "__main__":
    main()
