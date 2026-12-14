-- Top 3 most economical bowlers per match phase (minimum 300 legal balls).

-- Aggregate legal balls and bowler-charged runs (batter runs + wides/no-balls; excludes byes/leg-byes)
WITH bowler_phase AS (
    SELECT bowler_id, phase,
           SUM(CASE WHEN is_legal_ball THEN 1 ELSE 0 END) AS legal_balls,
           SUM(runs_batter + CASE WHEN extras_type LIKE '%wides%'
                                    OR extras_type LIKE '%noballs%'
                                  THEN runs_extras ELSE 0 END) AS runs_conceded
    FROM fact_deliveries
    WHERE NOT is_super_over
    GROUP BY bowler_id, phase
),
-- Compute economy rate and rank bowlers within each phase
ranked AS (
    SELECT p.player_name, b.phase, b.legal_balls, b.runs_conceded,
           ROUND(6.0 * b.runs_conceded / b.legal_balls, 2) AS economy,
           RANK() OVER (PARTITION BY b.phase
                        ORDER BY 6.0 * b.runs_conceded / b.legal_balls) AS rnk
    FROM bowler_phase b
    JOIN dim_player p ON p.player_id = b.bowler_id
    WHERE b.legal_balls >= 300
)
SELECT phase, rnk, player_name, legal_balls, economy
FROM ranked
WHERE rnk <= 3
ORDER BY phase, rnk;