"""
Data Quality Checks for DuckDB Staging and Reference Mapping Tables.

Defines SQL count-of-bad-rows checks over a temporary batch of match IDs
and executes them via run_checks(). Zero bad rows means a check passed.
"""
import pandas as pd

# BATCH QUERY & CHECK DEFINITIONS
BATCH = "SELECT match_id FROM qc_batch"

# Each check query returns the count of invalid rows for the current batch (0 = pass).
CHECKS = [
    ("match_id is not null",
     "SELECT (SELECT COUNT(*) FROM stg_matches WHERE match_id IS NULL)"
     " + (SELECT COUNT(*) FROM stg_deliveries WHERE match_id IS NULL)"),

    ("(match, innings, delivery_seq) is unique",
     f"SELECT COUNT(*) FROM (SELECT 1 FROM stg_deliveries WHERE match_id IN ({BATCH})"
     " GROUP BY match_id, innings_no, delivery_seq HAVING COUNT(*) > 1)"),

    ("batter and bowler exist in stg_players",
     f"SELECT COUNT(*) FROM stg_deliveries WHERE match_id IN ({BATCH}) AND ("
     " batter_id IS NULL OR batter_id NOT IN (SELECT player_id FROM stg_players)"
     " OR bowler_id IS NULL OR bowler_id NOT IN (SELECT player_id FROM stg_players))"),

    ("runs_total = runs_batter + runs_extras",
     f"SELECT COUNT(*) FROM stg_deliveries WHERE match_id IN ({BATCH})"
     " AND runs_total <> runs_batter + runs_extras"),

    ("venue exists in map_venue",
     f"SELECT COUNT(*) FROM stg_matches WHERE match_id IN ({BATCH})"
     " AND venue_raw NOT IN (SELECT raw_name FROM map_venue)"),

    ("teams exist in map_team",
     f"SELECT COUNT(*) FROM stg_matches WHERE match_id IN ({BATCH}) AND ("
     " team1_raw NOT IN (SELECT raw_name FROM map_team)"
     " OR team2_raw NOT IN (SELECT raw_name FROM map_team))"),

    ("over_no is between 1 and 20",
     f"SELECT COUNT(*) FROM stg_deliveries WHERE match_id IN ({BATCH})"
     " AND (over_no < 1 OR over_no > 20)"),

    ("each match has at least one delivery",
     f"SELECT COUNT(*) FROM stg_matches m WHERE m.match_id IN ({BATCH})"
     " AND NOT EXISTS (SELECT 1 FROM stg_deliveries d WHERE d.match_id = m.match_id)"),
]
    
# EXECUTION RUNNER
def run_checks(con, match_ids):
    """Run all quality checks for match_ids and return a list of (check_name, bad_count) failures."""
    # Register target match IDs as a temp table for scoped check queries
    con.register("qc_df", pd.DataFrame({"match_id": match_ids}))
    con.execute("CREATE OR REPLACE TEMP TABLE qc_batch AS SELECT match_id FROM qc_df")

    failures = []
    for name, sql in CHECKS:
        bad = con.execute(sql).fetchall()[0][0]
        print(f"  [{'OK  ' if bad == 0 else 'FAIL'}] {name}: {bad} invalid")
        if bad:
            failures.append((name, bad))
    return failures