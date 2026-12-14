"""
Sample Cricsheet Match Flattener Script.

Loads a single raw match JSON file (335982.json), flattens innings, overs,
and deliveries into a tabular DataFrame, and prints sample rows plus a
basic run-total consistency check.
"""
import json
from pathlib import Path
import pandas as pd

# LOAD RAW MATCH JSON
path = Path("data/raw/335982.json")
match = json.loads(path.read_text(encoding="utf-8"))
match_id = path.stem  # Filename without .json extension (e.g., "335982")

# FLATTEN DELIVERIES
rows = []
for innings_no, innings in enumerate(match["innings"], start=1):
    delivery_seq = 0  # Reset delivery counter at the start of each innings
    for over in innings["overs"]:
        for d in over["deliveries"]:
            delivery_seq += 1
            extras = d.get("extras", {})  # Default to empty dict when no extras exist
            rows.append({
                "match_id": match_id,
                "innings_no": innings_no,
                "delivery_seq": delivery_seq,
                "over_no": over["over"],
                "batter": d["batter"],
                "bowler": d["bowler"],
                "runs_batter": d["runs"]["batter"],
                "runs_extras": d["runs"]["extras"],
                "runs_total": d["runs"]["total"],
                "extras_type": ",".join(extras) or None,
                # Wides and no-balls do not count as legal deliveries
                "is_legal_ball": "wides" not in extras and "noballs" not in extras,
                "is_wicket": "wickets" in d,
            })

# SUMMARY & BASIC VALIDATION
df = pd.DataFrame(rows)
print(df.head(8).to_string())
print("\nTotal deliveries:", len(df))

# Check for any deliveries where total runs do not match batter + extras
bad = df[df.runs_total != df.runs_batter + df.runs_extras]
print("Rows where total != batter + extras:", len(bad))