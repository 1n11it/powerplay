"""
Reference Mapping Validation Script.

Validates team_map.csv and venue_map.csv for duplicate raw_name entries,
inconsistent canonical attributes per ID, and unmapped team or venue names
across raw Cricsheet match JSON files in data/raw.
"""
import csv
import json
import sys
from pathlib import Path

# LOAD REFERENCE MAPPINGS
def read_map(path):
    """Read a reference CSV mapping file into a list of row dictionaries."""
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


team_rows = read_map("data/ref/team_map.csv")
venue_rows = read_map("data/ref/venue_map.csv")

# Index rows by raw_name for fast lookup against raw match JSONs
team_map = {r["raw_name"]: r for r in team_rows}
venue_map = {r["raw_name"]: r for r in venue_rows}

problems = []


# CONSISTENCY & COVERAGE CHECKS

# Check 1: Each raw_name should appear at most once per mapping file
for label, rows in (("team_map", team_rows), ("venue_map", venue_rows)):
    seen = set()
    for r in rows:
        if r["raw_name"] in seen:
            problems.append(f"{label}: duplicate raw_name -> {r['raw_name']}")
        seen.add(r["raw_name"])

# Check 2: Each canonical ID should map consistently to the same name (and city)
checks = (
    ("team_map", team_rows, "team_id", ["team_name"]),
    ("venue_map", venue_rows, "venue_id", ["venue_name", "city"]),
)
for label, rows, id_col, cols in checks:
    values_by_id = {}
    for r in rows:
        values_by_id.setdefault(r[id_col], set()).add(tuple(r[c] for c in cols))
    for i, values in values_by_id.items():
        if len(values) > 1:
            problems.append(f"{label}: conflicting values for {id_col} {i} -> {values}")

# Check 3: Every team and venue in raw match JSONs must exist in the mappings
unmapped_teams, unmapped_venues = set(), set()
for path in sorted(Path("data/raw").glob("*.json")):
    info = json.loads(path.read_text(encoding="utf-8"))["info"]
    for t in info["teams"]:
        if t not in team_map:
            unmapped_teams.add(t)
    if info["venue"] not in venue_map:
        unmapped_venues.add(info["venue"])

for t in sorted(unmapped_teams):
    problems.append(f"team missing from mapping -> {t}")
for v in sorted(unmapped_venues):
    problems.append(f"venue missing from mapping -> {v}")

# SUMMARY & EXIT STATUS
print("Teams:", len(team_rows), "raw names ->", len({r['team_id'] for r in team_rows}), "teams")
print("Venues:", len(venue_rows), "raw names ->", len({r['venue_id'] for r in venue_rows}), "venues")

if problems:
    print("\nPROBLEMS:")
    for p in problems:
        print(" -", p)
    sys.exit(1)

print("\nAll checks passed: mappings are complete.")