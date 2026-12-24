-- One row per map that had a halftime leader, in the order the maps were played.
WITH halves AS (
  SELECT m.*, SUM(r.winner_team_id = m.team_a_id) AS half_a,
              SUM(r.winner_team_id = m.team_b_id) AS half_b
  FROM maps m
  JOIN rounds r ON r.game_id = m.game_id AND r.round_number <= 12
  GROUP BY m.game_id
)
SELECT game_id, map_name,
       MAX(half_a, half_b) AS lead,
       (half_a > half_b) <> (score_a > score_b) AS comeback,
       CASE WHEN (half_a > half_b) = (team_a_first_side = 'attack')
            THEN 'attack' ELSE 'defense' END AS leader_first_side,
       CASE WHEN half_a > half_b THEN team_a_id ELSE team_b_id END AS leader_id
FROM halves
WHERE half_a <> half_b
ORDER BY game_id;
