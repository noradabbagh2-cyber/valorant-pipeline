-- Comeback rate for each halftime score.
WITH halves AS (          -- one row per map: rounds each team won in rounds 1 to 12
  SELECT m.game_id, m.score_a, m.score_b,
         SUM(r.winner_team_id = m.team_a_id) AS half_a,
         SUM(r.winner_team_id = m.team_b_id) AS half_b
  FROM maps m
  JOIN rounds r ON r.game_id = m.game_id
  WHERE r.round_number <= 12
  GROUP BY m.game_id
),
leads AS (                -- did the halftime leader go on to lose?
  SELECT MAX(half_a, half_b) AS lead,
         MIN(half_a, half_b) AS trail,
         (half_a > half_b) <> (score_a > score_b) AS comeback
  FROM halves
  WHERE half_a <> half_b  -- at 6-6 nobody is leading
)
SELECT lead || '-' || trail AS halftime,
       COUNT(*)             AS maps,
       SUM(comeback)        AS comebacks,
       AVG(comeback)        AS comeback_rate
FROM leads
GROUP BY lead, trail
ORDER BY lead;
