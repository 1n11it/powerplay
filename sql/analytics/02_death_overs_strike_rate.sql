-- Top 10 fastest batters in death overs (minimum 200 legal balls faced).

-- Exclude wides so strike rate reflects legal deliveries faced
SELECT p.player_name,
       SUM(f.runs_batter) AS runs,
       COUNT(*) AS balls_faced,
       ROUND(100.0 * SUM(f.runs_batter) / COUNT(*), 2) AS strike_rate
FROM fact_deliveries f
JOIN dim_player p ON p.player_id = f.batter_id
WHERE f.phase = 'death'
  AND (f.extras_type IS NULL OR f.extras_type NOT LIKE '%wides%')
GROUP BY f.batter_id, p.player_name
HAVING COUNT(*) >= 200
ORDER BY strike_rate DESC
LIMIT 10;