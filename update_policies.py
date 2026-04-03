#!/usr/bin/env python3
"""
update_policies.py — Policy migration helper.

Merges new policy entries from reglamento.example.json into an existing
reglamento.json without overwriting any hotel-specific values.

Usage:
    python3 update_policies.py [--dry-run]

What it does:
    • Adds policies that exist in the example but are missing in the live file
    • Never modifies existing policies or hotel/checkin sections
    • Prints a summary of what was added

Safe to run on a live instance — only additive changes.
"""

import json
import os
import sys

DRY_RUN = "--dry-run" in sys.argv

BASE_DIR    = os.path.dirname(os.path.abspath(__file__))
LIVE_FILE   = os.path.join(BASE_DIR, "data", "reglamento.json")
EXAMPLE_FILE = os.path.join(BASE_DIR, "data", "reglamento.example.json")


def _load(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main() -> None:
    if not os.path.exists(LIVE_FILE):
        print(f"ERROR: {LIVE_FILE} not found. Run ./new_hotel.sh first.")
        sys.exit(1)
    if not os.path.exists(EXAMPLE_FILE):
        print(f"ERROR: {EXAMPLE_FILE} not found.")
        sys.exit(1)

    live    = _load(LIVE_FILE)
    example = _load(EXAMPLE_FILE)

    live_policies    = live.get("policies", [])
    example_policies = example.get("policies", [])

    live_ids = {p["id"] for p in live_policies}

    added = []
    for policy in example_policies:
        if policy["id"] not in live_ids:
            live_policies.append(policy)
            added.append(policy["id"])

    if not added:
        print("Nothing to add — all example policies already present in reglamento.json.")
        return

    live["policies"] = live_policies

    if DRY_RUN:
        print(f"DRY RUN — would add {len(added)} policy/policies: {', '.join(added)}")
        return

    with open(LIVE_FILE, "w", encoding="utf-8") as f:
        json.dump(live, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(f"Added {len(added)} new policy/policies to reglamento.json: {', '.join(added)}")
    print("Restart the agent to apply (or it will auto-reload on next request).")


if __name__ == "__main__":
    main()
