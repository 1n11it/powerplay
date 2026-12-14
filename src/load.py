"""
Mart and Reference Dimension Loader 

Creates analytical dimension and fact tables (dim_team, dim_venue,
dim_player, dim_match, fact_deliveries) plus reference mapping tables
(map_team, map_venue), and idempotently loads reference and batch data.
"""
import csv
import pandas as pd
from extract import create_tables, get_connection
from transform import create_staging_tables

# MART & MAPPING DDL
def create_mart_tables(con):
    """Create mart dimensions, fact_deliveries, and reference mapping tables."""
    con.execute("""
        CREATE TABLE IF NOT EXISTS dim_team (
            team_id INTEGER PRIMARY KEY, team_name VARCHAR)""")
    con.execute("""
        CREATE TABLE IF NOT EXISTS dim_venue (
            venue_id INTEGER PRIMARY KEY, venue_name VARCHAR, city VARCHAR)""")
    con.execute("""
        CREATE TABLE IF NOT EXISTS dim_player (
            player_id VARCHAR PRIMARY KEY, player_name VARCHAR)""")
    con.execute("""
        CREATE TABLE IF NOT EXISTS dim_match (
            match_id VARCHAR PRIMARY KEY, season_year INTEGER, match_date DATE,
            match_number INTEGER, stage VARCHAR, venue_id INTEGER,
            team1_id INTEGER, team2_id INTEGER, toss_winner_id INTEGER,
            toss_decision VARCHAR, first_batting_team_id INTEGER,
            winner_id INTEGER, decided_by_super_over BOOLEAN, result VARCHAR,
            win_by_runs INTEGER, win_by_wickets INTEGER, dls_applied BOOLEAN,
            player_of_match_id VARCHAR)""")
    con.execute("""
        CREATE TABLE IF NOT EXISTS fact_deliveries (
            match_id VARCHAR, innings_no INTEGER, delivery_seq INTEGER,
            over_no INTEGER, phase VARCHAR, is_super_over BOOLEAN,
            batting_team_id INTEGER, batter_id VARCHAR, bowler_id VARCHAR,
            non_striker_id VARCHAR, runs_batter INTEGER, runs_extras INTEGER,
            runs_total INTEGER, extras_type VARCHAR, is_legal_ball BOOLEAN,
            is_wicket BOOLEAN, wicket_kind VARCHAR, player_out_id VARCHAR,
            PRIMARY KEY (match_id, innings_no, delivery_seq))""")

    # Reference lookup tables mapping raw names to canonical IDs for SQL joins
    con.execute("""
        CREATE TABLE IF NOT EXISTS map_team (
            raw_name VARCHAR PRIMARY KEY, team_id INTEGER, team_name VARCHAR)""")
    con.execute("""
        CREATE TABLE IF NOT EXISTS map_venue (
            raw_name VARCHAR PRIMARY KEY, venue_id INTEGER,
            venue_name VARCHAR, city VARCHAR)""")



# REFERENCE & MART LOADERS
def load_reference(con):
    """Reload CSV reference mappings and rebuild small team/venue dimensions."""
    con.execute("DELETE FROM map_team")
    con.execute("DELETE FROM map_venue")
    with open("data/ref/team_map.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            con.execute("INSERT INTO map_team VALUES (?, ?, ?)",
                        [r["raw_name"], int(r["team_id"]), r["team_name"]])
    with open("data/ref/venue_map.csv", encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            con.execute("INSERT INTO map_venue VALUES (?, ?, ?, ?)",
                        [r["raw_name"], int(r["venue_id"]), r["venue_name"], r["city"]])

    # Rebuild compact dimensions directly from canonical mapping entries
    con.execute("DELETE FROM dim_team")
    con.execute("""INSERT INTO dim_team
                   SELECT DISTINCT team_id, team_name FROM map_team""")
    con.execute("DELETE FROM dim_venue")
    con.execute("""INSERT INTO dim_venue
                   SELECT DISTINCT venue_id, venue_name, city FROM map_venue""")


def load_marts(con, match_ids):
    """Idempotently load dim_player, dim_match, and fact_deliveries for match_ids."""
    con.register("batch_ids", pd.DataFrame({"match_id": match_ids}))

    # Append any newly encountered players to dim_player
    con.execute("""
        INSERT INTO dim_player
        SELECT player_id, player_name FROM stg_players
        WHERE player_id NOT IN (SELECT player_id FROM dim_player)""")

    # Remove existing rows for the batch before re-inserting
    con.execute("DELETE FROM fact_deliveries WHERE match_id IN (SELECT match_id FROM batch_ids)")
    con.execute("DELETE FROM dim_match WHERE match_id IN (SELECT match_id FROM batch_ids)")

    con.execute("""
        INSERT INTO dim_match
        SELECT
            m.match_id, m.season_year, m.match_date, m.match_number, m.stage,
            v.venue_id, t1.team_id, t2.team_id, tw.team_id, m.toss_decision,
            fb.team_id,
            COALESCE(w.team_id, el.team_id) AS winner_id,
            (m.eliminator_winner_raw IS NOT NULL) AS decided_by_super_over,
            m.result, m.win_by_runs, m.win_by_wickets, m.dls_applied,
            m.player_of_match_id
        FROM stg_matches m
        JOIN batch_ids b ON b.match_id = m.match_id
        LEFT JOIN map_venue v  ON v.raw_name  = m.venue_raw
        LEFT JOIN map_team  t1 ON t1.raw_name = m.team1_raw
        LEFT JOIN map_team  t2 ON t2.raw_name = m.team2_raw
        LEFT JOIN map_team  tw ON tw.raw_name = m.toss_winner_raw
        LEFT JOIN map_team  fb ON fb.raw_name = m.first_batting_team_raw
        LEFT JOIN map_team  w  ON w.raw_name  = m.winner_raw
        LEFT JOIN map_team  el ON el.raw_name = m.eliminator_winner_raw""")

    con.execute("""
        INSERT INTO fact_deliveries
        SELECT
            d.match_id, d.innings_no, d.delivery_seq, d.over_no, d.phase,
            d.is_super_over, bt.team_id, d.batter_id, d.bowler_id,
            d.non_striker_id, d.runs_batter, d.runs_extras, d.runs_total,
            d.extras_type, d.is_legal_ball, d.is_wicket, d.wicket_kind,
            d.player_out_id
        FROM stg_deliveries d
        JOIN batch_ids b ON b.match_id = d.match_id
        LEFT JOIN map_team bt ON bt.raw_name = d.batting_team_raw""")


# PIPELINE ENTRYPOINT
def run(match_ids=None):
    """Run reference and mart loads for all staged matches or a specified subset."""
    con = get_connection()
    create_tables(con)
    create_staging_tables(con)
    create_mart_tables(con)
    load_reference(con)
    if match_ids is None:
        match_ids = [r[0] for r in con.execute("SELECT match_id FROM stg_matches").fetchall()]
    load_marts(con, match_ids)

    # Print final row counts across all mart tables
    for t in ["dim_team", "dim_venue", "dim_player", "dim_match", "fact_deliveries"]:
        print(t, con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
    con.close()


if __name__ == "__main__":
    run()