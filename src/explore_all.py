"""
Raw Cricsheet JSON Schema & Data Profiler.

Scans all match JSON files in data/raw to inventory seasons, teams, venues,
JSON key shapes, extras/wicket edge cases, run-total mismatches, missing
player registry lookups, and malformed files before ETL ingestion.
"""
import json
from collections import Counter
from pathlib import Path

# DISCOVERY & AGGREGATION COUNTERS
files = sorted(Path("data/raw").glob("*.json"))
print("Files:", len(files))

seasons, teams, venues = Counter(), Counter(), Counter()
extras_types, delivery_keys = Counter(), Counter()
event_keys, outcome_keys = Counter(), Counter()
innings_counts = Counter()
no_city = no_winner = multi_wicket_balls = super_overs = 0
bad_totals = missing_registry = 0
errors = []

# PROFILING LOOP
for path in files:
    try:
        m = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        # Record unreadable or invalid JSON files without aborting the scan
        errors.append((path.name, str(e)))
        continue

    info = m["info"]
    seasons[str(info.get("season"))] += 1
    for t in info.get("teams", []):
        teams[t] += 1
    venues[info.get("venue")] += 1
    event_keys.update(info.get("event", {}).keys())
    outcome_keys.update(info.get("outcome", {}).keys())

    # Track match-level missing metadata and no-result/tie outcomes
    if "city" not in info:
        no_city += 1
    if "winner" not in info.get("outcome", {}):
        no_winner += 1

    people = info.get("registry", {}).get("people", {})
    innings_counts[len(m["innings"])] += 1

    for inn in m["innings"]:
        if inn.get("super_over"):
            super_overs += 1
        for over in inn["overs"]:
            for d in over["deliveries"]:
                delivery_keys.update(d.keys())
                extras_types.update(d.get("extras", {}).keys())
                if len(d.get("wickets", [])) > 1:
                    multi_wicket_balls += 1
                r = d["runs"]
                if r["total"] != r["batter"] + r["extras"]:
                    bad_totals += 1
                for who in (d["batter"], d["bowler"], d["non_striker"]):
                    if who not in people:
                        missing_registry += 1

# PROFILE SUMMARY OUTPUT
print("\nERRORS:", errors)
print("\nSEASONS:", sorted(seasons.items()))
print("\nTEAMS (%d):" % len(teams))
for t, c in sorted(teams.items()):
    print("  ", t, c)
print("\nVENUES: %d distinct names" % len(venues))
for v, c in sorted(venues.items(), key=lambda x: str(x[0])):
    print("  ", v, c)
print("\nEVENT keys:", dict(event_keys))
print("OUTCOME keys:", dict(outcome_keys))
print("DELIVERY keys:", dict(delivery_keys))
print("EXTRAS types:", dict(extras_types))
print("\nInnings per match:", dict(innings_counts))
print("Matches without city:", no_city)
print("Matches without winner:", no_winner)
print("Super over innings:", super_overs)
print("Deliveries with more than 1 wicket:", multi_wicket_balls)
print("total != batter+extras:", bad_totals)
print("Names missing from registry:", missing_registry)