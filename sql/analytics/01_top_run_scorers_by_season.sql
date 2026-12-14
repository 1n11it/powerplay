-- Top 3 run-scorers per season using RANK() (ties share rank and shift subsequent ranks).

-- Aggregate non-super-over batter runs per season
WITH season_runs AS (
    SELECT m.season_year, f.batter_id, p.player_name,
           SUM(f.runs_batter) AS runs
    FROM fact_deliveries f
    JOIN dim_match  m ON m.match_id  = f.match_id
    JOIN dim_player p ON p.player_id = f.batter_id
    WHERE NOT f.is_super_over
    GROUP BY m.season_year, f.batter_id, p.player_name
),
-- Rank batters within each season by total runs descending
ranked AS (
    SELECT *, RANK() OVER (PARTITION BY season_year ORDER BY runs DESC) AS rnk
    FROM season_runs
)
SELECT season_year, rnk, player_name, runs
FROM ranked
WHERE rnk <= 3
ORDER BY season_year, rnk, player_name;