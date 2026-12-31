#!/usr/bin/env python3
"""Find the entity IDs of your own heat pump controller parameters.

This package looks parameters up by number (selectattr + search), which works as long
as the number appears in the entity_id. That is true for BSB-LAN and Regoquest MQTT
setups, but NOT guaranteed for every integration. Run this before editing the package:
it shows which numbers exist on your system, and under which ID.

Usage:
    export HA_URL="http://homeassistant.local:8123"
    export HA_TOKEN="...."          # a long-lived access token
    python3 scripts/bsb_probe.py                 # default: 8412 8410 8425 8400 8407 3124 8820
    python3 scripts/bsb_probe.py 740 750 8425    # your own numbers

No dependencies outside the standard library.
"""
import json
import os
import sys
import urllib.request

DEFAULT_NUMBERS = ["8412", "8410", "8425", "8400", "8407", "3124", "8820"]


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
    numbers = sys.argv[1:] or DEFAULT_NUMBERS
    ents = states()
    print(f"{len(ents)} entities in the registry\n")
    for n in numbers:
        hits = [e for e in ents if n in e["entity_id"]]
        print(f"--- parameter {n}: {len(hits)} match(es)")
        for e in hits:
            attrs = e.get("attributes", {})
            unit = attrs.get("unit_of_measurement", "")
            print(f"    {e['entity_id']:<70} {e['state']} {unit}")
        if not hits:
            print("    MISSING -> the package falls back for this one; check the "
                  "number for your controller")
        print()


if __name__ == "__main__":
    main()
