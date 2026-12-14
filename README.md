# powerplay

Incremental ETL pipeline for IPL ball-by-ball data. Python + DuckDB, star schema, data quality checks, tests and CI.

[![Tests](https://github.com/1n11it/powerplay/actions/workflows/tests.yml/badge.svg)](https://github.com/1n11it/powerplay/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![DuckDB](https://img.shields.io/badge/DuckDB-FFF000?style=flat-square&logo=duckdb&logoColor=black)
![SQL](https://img.shields.io/badge/SQL-0284C7?style=flat-square&logo=databricks&logoColor=white)
![pytest](https://img.shields.io/badge/pytest-0A9EDC?style=flat-square&logo=pytest&logoColor=white)

## What it does

Reads Cricsheet's IPL match files (one nested JSON per match), cleans and flattens them, loads them into a star schema in DuckDB, and answers analytical questions with SQL. Re-running the pipeline only processes new matches and never creates duplicates.

- 1,243 matches, 295,732 deliveries, 964 players, 15 franchises, 36 venues, seasons 2008-2026
- Layers: raw -> staging -> marts
- Incremental (`load_log`) and idempotent (delete + insert per match)
- 8 data quality checks that stop the pipeline on failure
- 5 analytical queries using window functions, 15 pytest tests, GitHub Actions CI

## Business questions

The model was designed backwards from five questions an analyst would ask. Every column in the marts exists because one of them needs it.

| # | Question | Query | What it needs |
|---|---|---|---|
| 1 | Who were the top run-scorers in each season? | `01_top_run_scorers_by_season.sql` | batter, runs off the bat, clean season year |
| 2 | Who has the best strike rate in the death overs? | `02_death_overs_strike_rate.sql` | batter, over number and phase, balls faced (wides excluded) |
| 3 | How does an innings build up, over by over? | `03_innings_running_total.sql` | innings, ball order (`delivery_seq`), runs and wickets |
| 4 | Which bowlers are the most economical in each phase? | `04_phase_wise_bowler_economy.sql` | bowler, phase, legal balls, runs conceded |
| 5 | Does batting first win more at a given venue? | `05_venue_bat_first_win_pct.sql` | venue, first batting team, winner |

The data model also answers many other questions without any change, because the grain is one ball. Anything per batter, bowler, over, match, venue or season is an aggregation of `fact_deliveries`.

## Architecture

```mermaid
flowchart LR
    A["Cricsheet JSON (data/raw)"] --> B["src/extract.py"]
    B --> C[("raw_matches")]
    C --> D["src/transform.py"]
    D --> E[("stg_matches, stg_deliveries, stg_players")]
    E --> F{"src/quality.py: 8 checks"}
    F -->|pass| G["src/load.py"]
    F -->|fail| X["pipeline stops with the reason"]
    G --> H[("marts: dim_* and fact_deliveries")]
    H --> R["run_pipeline.py marks matches as done"]
    R --> L[("load_log")]
    H --> Q["sql/analytics"]
```
`run_pipeline.py` runs these steps in order.

| Layer | Tables | Purpose |
|---|---|---|
| Raw | `raw_matches` | The JSON exactly as received, plus `source_file` and `loaded_at`. Never edited. |
| Staging | `stg_matches`, `stg_deliveries`, `stg_players` | Flattened and cleaned. Team and venue names are still raw. |
| Marts | `dim_match`, `dim_team`, `dim_venue`, `dim_player`, `fact_deliveries` | Star schema used for analysis. |
| Control | `load_log` | Matches that passed every step. Written last. |

## Key design decisions

- **Grain of `fact_deliveries`: one ball.** It is the smallest unit, so over, innings, match and season can all be aggregated from it.
- **Row key: `(match_id, innings_no, delivery_seq)`.** `delivery_seq` is a counter built in staging. The source field `actual_delivery` repeats on wides and no-balls, so it cannot identify a row.
- **Players keyed by the registry ID** from the source file, not by name, because names are neither unique nor stable.
- **Teams and venues keyed by IDs from mapping files** (`data/ref/team_map.csv`, `venue_map.csv`) because the source has renames and spelling variants. A name missing from the mapping stops the pipeline.
- **Incremental, in two places:** `extract.py` loads only files that are not already in `raw_matches`. Staging, the quality checks and the mart load only touch matches that are not yet in `load_log`.
- **Idempotent:** a match's old rows are deleted before its new rows are inserted. `run_pipeline.py` writes `load_log` last, only after the checks and the mart load have succeeded.
- **ELT:** raw JSON is loaded first, transformation happens afterwards.

## Data dictionary

### fact_deliveries (one row per ball)

| Column | Meaning |
|---|---|
| match_id, innings_no, delivery_seq | Row key. `delivery_seq` counts every ball in the innings, wides included. |
| over_no | Over number, 1-20 (the source is 0-based). |
| phase | `powerplay` (overs 1-6), `middle` (7-15), `death` (16-20), `super_over`. |
| is_super_over | True for super over innings. |
| batting_team_id | Team batting in this innings. |
| batter_id, bowler_id, non_striker_id | Player IDs (registry). |
| runs_batter, runs_extras, runs_total | Runs off the bat, extras, and their sum. |
| extras_type | Comma-separated: wides, noballs, byes, legbyes, penalty. |
| is_legal_ball | False for wides and no-balls. Used for the bowler's legal balls. |
| is_wicket, wicket_kind, player_out_id | Wicket details if one fell on this ball. |

### dim_match (one row per match)

| Column | Meaning |
|---|---|
| match_id | Cricsheet match ID (from the file name). |
| season_year | Clean season year (2008-2026). |
| match_date, match_number, stage | `match_number` is empty for playoffs, which have a `stage` instead. |
| venue_id, team1_id, team2_id | Foreign keys. |
| toss_winner_id, toss_decision | Toss result. |
| first_batting_team_id | Team that batted first. |
| winner_id | Winner. If a tie was decided by a super over, the super over winner. Empty for no-result matches. |
| decided_by_super_over | True when the winner came from a super over. |
| result, win_by_runs, win_by_wickets, dls_applied | Outcome details. |
| player_of_match_id | First player of the match listed. |

### Other tables

| Table | Columns |
|---|---|
| dim_team | `team_id`, `team_name` (latest franchise name) |
| dim_venue | `venue_id`, `venue_name`, `city` |
| dim_player | `player_id`, `player_name` |
| load_log | `match_id`, `processed_at`, `rows_loaded`, `status` |

### Relationships

These are joins by convention, not database `FOREIGN KEY` constraints.

| Column | Joins to |
|---|---|
| `fact_deliveries.match_id` | `dim_match.match_id` |
| `fact_deliveries.batter_id`, `bowler_id`, `non_striker_id`, `player_out_id` | `dim_player.player_id` |
| `fact_deliveries.batting_team_id` | `dim_team.team_id` |
| `dim_match.venue_id` | `dim_venue.venue_id` |
| `dim_match.team1_id`, `team2_id`, `toss_winner_id`, `first_batting_team_id`, `winner_id` | `dim_team.team_id` |
| `dim_match.player_of_match_id` | `dim_player.player_id` |

## Data quality checks

Run on staging before anything reaches the marts. If one fails the pipeline stops and prints which one.

1. `match_id` is never null
2. `(match_id, innings_no, delivery_seq)` is unique
3. Every batter and bowler exists in the player table
4. `runs_total = runs_batter + runs_extras`
5. Every venue name is in the venue mapping
6. Every team name is in the team mapping
7. `over_no` is between 1 and 20
8. Every match has at least one delivery

## Known data issues and how they are handled

- **Season formats are mixed** (`2007/08`, `2009/10`, `2020/21`, plain years). A "+1" rule would merge `2020/21` into the 2021 season, so a small mapping is used.
- **19 team names for 15 franchises** (renames such as Delhi Daredevils -> Delhi Capitals). Mapped to one franchise ID.
- **41 venue names for 36 venues** (renames and spelling variants). Mapped to one venue ID. Treating the old and rebuilt Motera stadium as one venue is a judgement call.
- **City is missing in 51 matches**, so city lives in `dim_venue`, not in `dim_match`.
- **`actual_delivery` repeats** on wides and no-balls, so a separate `delivery_seq` is used as the key.
- **25 matches have no `winner`:** 16 are ties decided by a super over (winner taken from `eliminator`, flagged with `decided_by_super_over`) and 9 are no-results.
- **Super overs** exist in 16 matches. They are flagged and excluded from season run totals and bowler economy.
- **`match_number` is missing for 74 playoff matches**, which have `stage` instead.
- **Over numbers are 0-based** in the source and converted to 1-20.
- **A no-ball is not a legal ball for the bowler but is a ball faced by the batter**, so batter strike rate excludes only wides.
- **Bowler economy is approximate** for the 28 balls that carry more than one extras type.
- A silent bug (a misspelled `noballs` key made every no-ball count as legal) was caught by a unit test.

## Sample queries and results

Queries are in `sql/analytics`. Run them all with `python run_queries.py`.

**1. Who were the top run-scorers in each season?** (`RANK` over season)

| season | rank | player | runs |
|---|---|---|---|
| 2016 | 1 | V Kohli | 973 |
| 2022 | 1 | JC Buttler | 863 |
| 2023 | 1 | Shubman Gill | 890 |

**2. Who has the best strike rate in the death overs?** (min 200 balls faced)

| player | runs | balls | strike rate |
|---|---|---|---|
| AB de Villiers | 1868 | 838 | 222.91 |
| CH Gayle | 581 | 284 | 204.58 |
| RR Pant | 1095 | 540 | 202.78 |

**3. How does an innings build up, over by over?** (`SUM() OVER`, match 335982): the first innings ends on 222, the second on 82 (all out).

**4. Which bowlers are the most economical in each phase?** (min 300 legal balls)

| phase | bowler | economy |
|---|---|---|
| powerplay | DW Steyn | 6.26 |
| middle | MM Patel | 6.02 |
| death | SP Narine | 7.25 |

**5. Does batting first win more at a given venue?** (min 20 matches with a result)

| venue | matches | bat-first win % |
|---|---|---|
| Maharashtra Cricket Association Stadium, Pune | 51 | 54.9 |
| MA Chidambaram Stadium, Chennai | 98 | 54.1 |
| Sawai Mansingh Stadium, Jaipur | 68 | 35.3 |

## How to run

```
pip install -r requirements.txt
```

1. Download the IPL JSON zip from [Cricsheet](https://cricsheet.org/downloads/) and extract it into `data/raw/` (check Cricsheet's terms before redistributing the data).
2. Run the pipeline: `python run_pipeline.py`. Run it again and it reports that nothing is new.
3. Run the queries: `python run_queries.py`
4. Run the tests: `pytest`

## Project structure

```
powerplay/
  data/raw/            Cricsheet JSON (not in git)
  data/ref/            team_map.csv, venue_map.csv
  scripts/             data profiling and mapping validation
  src/                 extract.py, transform.py, load.py, quality.py
  sql/analytics/       the 5 queries
  tests/               pytest tests
  run_pipeline.py      runs extract -> transform -> checks -> load
  run_queries.py       runs all analytical queries
```

## Why DuckDB and not Spark / Airflow / dbt

The data is about 300,000 rows. DuckDB handles it in seconds on a laptop with full SQL, window functions included, and no server. Spark, Kafka, Airflow and dbt would add complexity without solving a problem at this scale.