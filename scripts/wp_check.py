#!/usr/bin/env python3
"""Health check for the wp_cop package: is it actually producing numbers?

Prints every entity the package owns, its state and unit, and then flags the four
failure modes that were actually observed while building this:

  1. entity_id carries a _2 / _3 suffix
     -> an old, unavailable registry entry still occupies the base ID. The templates
        reference the base ID, so they divide by an unavailable value and read unknown.
  2. unit "kkWh" on an integration sensor
     -> `unit_prefix: k` was added while the source is already in kW; the counter runs
        1000x too high.
  3. a source sensor is unavailable while the COP that uses it is unknown
  4. the day/hour counters are still 0 because the package was just reloaded; the COP
     needs th > 0 AND el > threshold before it reports anything

Usage:
    export HA_URL="http://homeassistant.local:8123"
    export HA_TOKEN="...."
    python3 scripts/wp_check.py
"""
import json
import os
import sys
import urllib.request

PREFIXES = ("sensor.wp_",)


def states():
    url = os.environ.get("HA_URL", "http://homeassistant.local:8123").rstrip("/")
    token = os.environ.get("HA_TOKEN")
    if not token:
        sys.exit("Set HA_TOKEN (a long-lived access token) and optionally HA_URL.")
    req = urllib.request.Request(f"{url}/api/states",
                                headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def main():
    mine = [e for e in states() if e["entity_id"].startswith(PREFIXES)]
    ids = {e["entity_id"] for e in mine}
    problems = []

    for e in sorted(mine, key=lambda x: x["entity_id"]):
        eid, st = e["entity_id"], e["state"]
        attrs = e.get("attributes", {})
        unit = attrs.get("unit_of_measurement", "")
        print(f"{eid:<34} {st:<12} {unit:<6} updated {e.get('last_updated','')[:19]}")
        if eid.endswith(("_2", "_3")):
            problems.append(f"{eid}: suffix -> base ID is taken by a stale entry")
        if "kkWh" in unit or "MMWh" in unit:
            problems.append(f"{eid}: unit {unit} -> remove unit_prefix from the "
                            "integration platform")
        if st in ("unavailable", "unknown"):
            problems.append(f"{eid}: state {st}")

    print()
    if problems:
        print("FLAGGED:")
        for p in problems:
            print(f"  ! {p}")
    else:
        print("No structural problems found.")

    print()
    print("COP chain (a period COP stays unknown until both counters are above their "
          "threshold):")
    for name in ("sensor.wp_cop_now", "sensor.wp_cop_day", "sensor.wp_cop_hour"):
        e = next((x for x in mine if x["entity_id"] == name), None)
        if e:
            a = e.get("attributes", {})
            detail = ", ".join(f"{k}={v}" for k, v in a.items())
            print(f"  {name:<22} {e['state']:<8} {detail}")
    missing = [n for n in ("sensor.wp_cop_now", "sensor.wp_cop_day", "sensor.wp_cop_hour")
               if n not in ids]
    for n in missing:
        print(f"  {n:<22} NOT PRESENT -> package not loaded, or IDs differ")


if __name__ == "__main__":
    main()
