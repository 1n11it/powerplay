-- Over-by-over cumulative runs and wickets for match 335982 (excluding super overs).

-- Aggregate total runs and wickets per over within each innings
WITH per_over AS (
    SELECT innings_no, over_no,
           SUM(runs_total) AS runs_in_over,
           SUM(is_wicket::INT) AS wickets
    FROM fact_deliveries
    WHERE match_id = '335982' AND NOT is_super_over
    GROUP BY innings_no, over_no
)
-- Compute cumulative totals across overs for each innings
SELECT innings_no, over_no, runs_in_over,
       SUM(runs_in_over) OVER (PARTITION BY innings_no ORDER BY over_no) AS running_total,
       SUM(wickets)      OVER (PARTITION BY innings_no ORDER BY over_no) AS wickets_so_far
FROM per_over
ORDER BY innings_no, over_no;