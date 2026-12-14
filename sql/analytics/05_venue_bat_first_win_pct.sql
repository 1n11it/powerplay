-- Batting-first win percentage per venue for decided matches (minimum 20 matches).

-- Filter to matches with a decided winner and require at least 20 such matches per venue
SELECT v.venue_name, v.city,
       COUNT(*) AS matches,
       SUM((m.winner_id = m.first_batting_team_id)::INT) AS won_batting_first,
       ROUND(100.0 * SUM((m.winner_id = m.first_batting_team_id)::INT) / COUNT(*), 1) AS bat_first_win_pct
FROM dim_match m
JOIN dim_venue v ON v.venue_id = m.venue_id
WHERE m.winner_id IS NOT NULL
GROUP BY v.venue_id, v.venue_name, v.city
HAVING COUNT(*) >= 20
ORDER BY bat_first_win_pct DESC;