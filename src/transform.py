"""
Match Flattening and DuckDB Staging Transformer

Parses raw Cricsheet match JSON into normalized match, delivery, and player
records, creates staging tables (stg_matches, stg_deliveries, stg_players),
and idempotently loads pending matches into DuckDB.
"""
import json
import pandas as pd
from extract import create_tables, get_connection


# SEASON & PHASE HELPERS
# Map split season strings to the calendar year the season concluded/aligned on
SEASON_FIX = {"2007/08": 2008, "2009/10": 2010, "2020/21": 2020}

def get_season_year(season):
    """Return integer season_year for a raw season string or year."""
    season = str(season)
    if season in SEASON_FIX:
        return SEASON_FIX[season]
    return int(season)

def get_phase(over_no, is_super_over):
    """Map 1-based over_no and super-over flag to match phase."""
    if is_super_over:
        return "super_over"
    if over_no <= 6:
        return "powerplay"
    elif over_no <= 15:  # Middle overs end after over 15
        return "middle"
    else:
        return "death"

# MATCH FLATTENING
def parse_outcome(outcome):
    """Extract match result, margin, and DLS indicator from Cricsheet outcome dict."""
    by = outcome.get("by", {})
    return {
        "winner_raw": outcome.get("winner"),
        "eliminator_winner_raw": outcome.get("eliminator"),
        "result": outcome.get("result"),
        "win_by_runs": by.get("runs"),
        "win_by_wickets": by.get("wickets"),
        "dls_applied": "method" in outcome,
    }

def flatten_match(match_id, raw_json):
    """Flatten a single match JSON string into match metadata, deliveries, and players."""
    m = json.loads(raw_json)
    info = m["info"]
    people = info["registry"]["people"]  # Player name -> registry ID lookup
    event = info.get("event", {})
    toss = info.get("toss", {})
    pom = info.get("player_of_match", [])
    innings_list = m["innings"]

    match_row = {
        "match_id": match_id,
        "season_raw": str(info["season"]),
        "season_year": get_season_year(info["season"]),
        "match_date": info["dates"][0],
        "match_number": event.get("match_number"),
        "stage": event.get("stage"),
        "venue_raw": info["venue"],
        "team1_raw": info["teams"][0],
        "team2_raw": info["teams"][1],
        "toss_winner_raw": toss.get("winner"),
        "toss_decision": toss.get("decision"),
        "first_batting_team_raw": innings_list[0]["team"],
        "player_of_match_id": people[pom[0]] if pom else None,
        "has_super_over": any(i.get("super_over") for i in innings_list),
        **parse_outcome(info.get("outcome", {})),
    }

    deliveries = []
    for innings_no, inn in enumerate(innings_list, start=1):
        is_super_over = bool(inn.get("super_over", False))
        delivery_seq = 0
        for over in inn["overs"]:
            over_no = over["over"] + 1  # Convert 0-based over index (0-19) to 1-based (1-20)
            phase = get_phase(over_no, is_super_over)
            for d in over["deliveries"]:
                delivery_seq += 1
                extras = d.get("extras", {})
                wickets = d.get("wickets", [])
                w = wickets[0] if wickets else None
                deliveries.append({
                    "match_id": match_id,
                    "innings_no": innings_no,
                    "delivery_seq": delivery_seq,
                    "over_no": over_no,
                    "actual_delivery": str(d["actual_delivery"]),
                    "phase": phase,
                    "is_super_over": is_super_over,
                    "batting_team_raw": inn["team"],
                    "batter_id": people[d["batter"]],
                    "bowler_id": people[d["bowler"]],
                    "non_striker_id": people[d["non_striker"]],
                    "runs_batter": d["runs"]["batter"],
                    "runs_extras": d["runs"]["extras"],
                    "runs_total": d["runs"]["total"],
                    "extras_type": ",".join(sorted(extras)) or None,
                    "is_legal_ball": "wides" not in extras and "noballs" not in extras,  # Excludes wides and no-balls
                    "is_wicket": w is not None,
                    "wicket_kind": w["kind"] if w else None,
                    "player_out_id": people[w["player_out"]] if w else None,
                })

    players = [{"player_id": pid, "player_name": name} for name, pid in people.items()]
    return match_row, deliveries, players


# STAGING DDL & PIPELINE RUNNER
def create_staging_tables(con):
    """Create staging tables (stg_matches, stg_deliveries, stg_players) if not present."""
    con.execute("""
        CREATE TABLE IF NOT EXISTS stg_matches (
            match_id VARCHAR PRIMARY KEY,
            season_raw VARCHAR, season_year INTEGER, match_date DATE,
            match_number INTEGER, stage VARCHAR, venue_raw VARCHAR,
            team1_raw VARCHAR, team2_raw VARCHAR,
            toss_winner_raw VARCHAR, toss_decision VARCHAR,
            first_batting_team_raw VARCHAR, player_of_match_id VARCHAR,
            has_super_over BOOLEAN,
            winner_raw VARCHAR, eliminator_winner_raw VARCHAR, result VARCHAR,
            win_by_runs INTEGER, win_by_wickets INTEGER, dls_applied BOOLEAN
        )""")
    con.execute("""
        CREATE TABLE IF NOT EXISTS stg_deliveries (
            match_id VARCHAR, innings_no INTEGER, delivery_seq INTEGER,
            over_no INTEGER, actual_delivery VARCHAR, phase VARCHAR,
            is_super_over BOOLEAN, batting_team_raw VARCHAR,
            batter_id VARCHAR, bowler_id VARCHAR, non_striker_id VARCHAR,
            runs_batter INTEGER, runs_extras INTEGER, runs_total INTEGER,
            extras_type VARCHAR, is_legal_ball BOOLEAN,
            is_wicket BOOLEAN, wicket_kind VARCHAR, player_out_id VARCHAR,
            PRIMARY KEY (match_id, innings_no, delivery_seq)
        )""")
    con.execute("""
        CREATE TABLE IF NOT EXISTS stg_players (
            player_id VARCHAR PRIMARY KEY, player_name VARCHAR
        )""")


def run():
    """Transform un-staged raw matches and load them into DuckDB staging tables."""
    con = get_connection()
    create_tables(con)
    create_staging_tables(con)

    # Select matches present in raw_matches that have not yet been recorded in load_log
    pending = con.execute("""
        SELECT match_id, raw_json FROM raw_matches
        WHERE match_id NOT IN (SELECT match_id FROM load_log)
        ORDER BY match_id
    """).fetchall()
    print(f"Matches queued for staging: {len(pending)}")
    if not pending:
        con.close()
        return

    match_rows, delivery_rows, player_rows = [], [], []
    for match_id, raw_json in pending:
        m_row, d_rows, p_rows = flatten_match(match_id, raw_json)
        match_rows.append(m_row)
        delivery_rows.extend(d_rows)
        player_rows.extend(p_rows)

    con.register("df_matches", pd.DataFrame(match_rows).convert_dtypes())
    con.register("df_deliveries", pd.DataFrame(delivery_rows).convert_dtypes())
    con.register("df_players", pd.DataFrame(player_rows).convert_dtypes())

    # Idempotent reload: remove any existing rows for these matches before inserting
    con.execute("DELETE FROM stg_deliveries WHERE match_id IN (SELECT match_id FROM df_matches)")
    con.execute("DELETE FROM stg_matches WHERE match_id IN (SELECT match_id FROM df_matches)")
    con.execute("INSERT INTO stg_matches BY NAME SELECT * FROM df_matches")
    con.execute("INSERT INTO stg_deliveries BY NAME SELECT * FROM df_deliveries")
    con.execute("""
        INSERT INTO stg_players
        SELECT player_id, MIN(player_name) FROM df_players
        WHERE player_id NOT IN (SELECT player_id FROM stg_players)
        GROUP BY player_id
    """)

    # Print staging counts, run-sum check, and phase distribution summary
    print("stg_matches:", con.execute("SELECT COUNT(*) FROM stg_matches").fetchone()[0])
    print("stg_deliveries:", con.execute("SELECT COUNT(*) FROM stg_deliveries").fetchone()[0])
    print("stg_players:", con.execute("SELECT COUNT(*) FROM stg_players").fetchone()[0])
    print("total != batter+extras:", con.execute(
        "SELECT COUNT(*) FROM stg_deliveries WHERE runs_total <> runs_batter + runs_extras"
    ).fetchone()[0])
    print(con.execute("""
        SELECT phase, MIN(over_no) AS from_over, MAX(over_no) AS to_over, COUNT(*) AS balls
        FROM stg_deliveries GROUP BY phase ORDER BY from_over, to_over
    """).df())
    con.close()


if __name__ == "__main__":
    run()