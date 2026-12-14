"""
Unit Tests for Match Flattening and Transformation Helpers.

Verifies season year parsing, match phase boundaries, delivery sequencing,
legal-ball rules, wicket extraction, run totals, player registry mapping,
and match/outcome fields.
"""
import json
from transform import flatten_match, get_phase, get_season_year, parse_outcome

# TEST FIXTURES & HELPERS
def make_match():
    """Build a minimal synthetic Cricsheet-style match payload for testing."""
    def ball(batter_runs, extras_runs, extras=None, wicket=None):
        # Construct a single delivery dict with optional extras and wicket
        d = {
            "batter": "Player One", "bowler": "Bowler One", "non_striker": "Player Two",
            "actual_delivery": "0.1",
            "runs": {"batter": batter_runs, "extras": extras_runs,
                     "total": batter_runs + extras_runs},
        }
        if extras:
            d["extras"] = extras
        if wicket:
            d["wickets"] = [wicket]
        return d

    return {
        "info": {
            "season": "2020/21", "dates": ["2020-09-19"], "venue": "Test Ground",
            "teams": ["Team A", "Team B"],
            "event": {"name": "Indian Premier League", "match_number": 1},
            "toss": {"winner": "Team A", "decision": "bat"},
            "outcome": {"winner": "Team A", "by": {"runs": 5}},
            "player_of_match": ["Player One"],
            "registry": {"people": {"Player One": "id1", "Player Two": "id2",
                                    "Bowler One": "id3"}},
        },
        # Include deliveries across over 0 (powerplay) and over 15 (death)
        "innings": [{"team": "Team A", "overs": [
            {"over": 0, "deliveries": [
                ball(0, 1, {"wides": 1}),
                ball(4, 0),
                ball(4, 1, {"noballs": 1}),
                ball(0, 0, wicket={"player_out": "Player One", "kind": "bowled"}),
            ]},
            {"over": 15, "deliveries": [ball(6, 0)]},
        ]}],
    }


def flatten():
    """Flatten the sample match JSON string into match, delivery, and player records."""
    return flatten_match("m1", json.dumps(make_match()))

# SEASON & PHASE TESTS

def test_season_year_mapping():
    """Check single-year and split-season strings map to expected season_year."""
    assert get_season_year("2007/08") == 2008
    assert get_season_year("2009/10") == 2010
    assert get_season_year("2020/21") == 2020
    assert get_season_year("2023") == 2023

def test_over_is_one_based_and_phase():
    """Verify 0-indexed overs convert to 1-based over_no and map to phases."""
    _, deliveries, _ = flatten()
    assert deliveries[0]["over_no"] == 1
    assert deliveries[0]["phase"] == "powerplay"
    assert deliveries[-1]["over_no"] == 16
    assert deliveries[-1]["phase"] == "death"

def test_phase_boundaries():
    """Verify over cutoffs for powerplay, middle, death, and super over."""
    assert get_phase(6, False) == "powerplay"
    assert get_phase(7, False) == "middle"
    assert get_phase(15, False) == "middle"
    assert get_phase(16, False) == "death"
    assert get_phase(1, True) == "super_over"

# DELIVERY & WICKET TESTS

def test_delivery_seq_counts_every_ball_including_wides():
    """Ensure delivery_seq increments on every ball, including wides and no-balls."""
    _, deliveries, _ = flatten()
    assert [d["delivery_seq"] for d in deliveries] == [1, 2, 3, 4, 5]

def test_wides_and_noballs_are_not_legal():
    """Ensure wides and no-balls are marked non-legal while regular balls are legal."""
    _, deliveries, _ = flatten()
    assert [d["is_legal_ball"] for d in deliveries] == [False, True, False, True, True]

def test_wicket_fields():
    """Check wicket flag, dismissal kind, and dismissed player ID extraction."""
    _, deliveries, _ = flatten()
    w = deliveries[3]
    assert w["is_wicket"] is True
    assert w["wicket_kind"] == "bowled"
    assert w["player_out_id"] == "id1"
    assert deliveries[1]["is_wicket"] is False

def test_runs_add_up():
    """Verify total runs equal batter runs plus extras on every delivery."""
    _, deliveries, _ = flatten()
    for d in deliveries:
        assert d["runs_total"] == d["runs_batter"] + d["runs_extras"]

# PLAYER, MATCH & OUTCOME TESTS

def test_player_ids_come_from_registry():
    """Check player IDs resolve from the match registry across deliveries and metadata."""
    match_row, deliveries, players = flatten()
    assert deliveries[0]["batter_id"] == "id1"
    assert deliveries[0]["bowler_id"] == "id3"
    assert match_row["player_of_match_id"] == "id1"
    assert {"player_id": "id2", "player_name": "Player Two"} in players

def test_match_row_basics():
    """Verify core match-level metadata fields on the flattened match row."""
    match_row, _, _ = flatten()
    assert match_row["season_year"] == 2020
    assert match_row["match_number"] == 1
    assert match_row["first_batting_team_raw"] == "Team A"
    assert match_row["has_super_over"] is False

def test_outcome_for_super_over_tie():
    """Check super-over tie (eliminator) parsing leaves winner_raw as None."""
    out = parse_outcome({"result": "tie", "eliminator": "Team B"})
    assert out["winner_raw"] is None
    assert out["eliminator_winner_raw"] == "Team B"
    assert out["win_by_runs"] is None