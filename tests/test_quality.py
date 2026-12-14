"""
Data Quality Tests for DuckDB Staging and Mart Checks.

Verifies that valid match/delivery records pass all quality checks and
that anomalies (bad run totals, unmapped venues/players, out-of-range overs)
are caught by quality.run_checks().
"""
import duckdb
import quality
from load import create_mart_tables
from transform import create_staging_tables

# TEST DATABASE FIXTURES & HELPERS
def make_db(venue_raw="Test Ground", batter_id="p1", runs_total=4, over_no=1):
    """Create an in-memory DuckDB instance seeded with staging and mapping rows."""
    con = duckdb.connect(":memory:")
    create_staging_tables(con)
    create_mart_tables(con)

    # Seed reference mappings and sample staging players
    con.execute("INSERT INTO map_venue VALUES ('Test Ground', 1, 'Test Ground', 'Testville')")
    con.execute("INSERT INTO map_team VALUES ('Team A', 1, 'Team A'), ('Team B', 2, 'Team B')")
    con.execute("INSERT INTO stg_players VALUES ('p1', 'Player One'), ('p2', 'Bowler One')")

    # Seed sample match and delivery rows
    con.execute("""INSERT INTO stg_matches (match_id, venue_raw, team1_raw, team2_raw)
                   VALUES ('m1', ?, 'Team A', 'Team B')""", [venue_raw])
    con.execute("""INSERT INTO stg_deliveries
                   (match_id, innings_no, delivery_seq, over_no, batter_id, bowler_id,
                    runs_batter, runs_extras, runs_total)
                   VALUES ('m1', 1, 1, ?, ?, 'p2', 4, 0, ?)""",
                [over_no, batter_id, runs_total])
    return con

def failed_names(con):
    """Return the list of check names that failed for match 'm1'."""
    return [name for name, _ in quality.run_checks(con, ["m1"])]

# QUALITY CHECK TESTS

def test_clean_data_passes_all_checks():
    """Verify valid records produce zero failed quality checks."""
    assert failed_names(make_db()) == []

def test_wrong_run_total_is_caught():
    """Catch deliveries where runs_total does not equal runs_batter + runs_extras."""
    assert "runs_total = runs_batter + runs_extras" in failed_names(make_db(runs_total=5))

def test_unknown_venue_is_caught():
    """Catch matches referencing a venue missing from map_venue."""
    assert "venue exists in map_venue" in failed_names(make_db(venue_raw="Unknown Ground"))

def test_unknown_player_is_caught():
    """Catch deliveries referencing a batter or bowler missing from stg_players."""
    assert "batter and bowler exist in stg_players" in failed_names(make_db(batter_id="p99"))

def test_over_out_of_range_is_caught():
    """Catch deliveries with over_no outside the valid 1-to-20 range."""
    assert "over_no is between 1 and 20" in failed_names(make_db(over_no=21))