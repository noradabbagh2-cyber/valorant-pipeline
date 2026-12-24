-- After losing a pistol round (1 or 13), is it better to save or to force buy?
WITH pistols AS (          -- pistol rounds with at least three more rounds certain to follow
  SELECT p.game_id, p.round_number, p.winner_team_id
  FROM rounds p
  JOIN maps m ON m.game_id = p.game_id
  JOIN rounds s ON s.game_id = p.game_id AND s.round_number <= p.round_number
  WHERE p.round_number IN (1, 13)
  GROUP BY p.game_id, p.round_number
  -- Neither team has more than 9, so nobody can reach 13 within three rounds.
  -- Filtering on the score BEFORE the buy matters: dropping maps that happened to
  -- end early would remove failed force buys and make forcing look better.
  HAVING SUM(s.winner_team_id = m.team_a_id) <= 9
     AND SUM(s.winner_team_id = m.team_b_id) <= 9
),
next_round AS (            -- what the pistol loser bought in the round after it
  SELECT p.game_id, p.round_number AS pistol, e.team_id,
         CASE WHEN e.buy_type = 'Eco' THEN 'Eco' ELSE 'Force' END AS choice
  FROM pistols p
  JOIN economy e ON e.game_id = p.game_id
                AND e.round_number = p.round_number + 1
                AND e.team_id <> p.winner_team_id
),
results AS (               -- how the three rounds after the pistol went
  SELECT n.game_id, n.pistol, n.choice,
         SUM(r.winner_team_id = n.team_id AND r.round_number = n.pistol + 1) AS won_next,
         SUM(r.winner_team_id = n.team_id) AS won_of_3
  FROM next_round n
  JOIN rounds r ON r.game_id = n.game_id
               AND r.round_number BETWEEN n.pistol + 1 AND n.pistol + 3
  GROUP BY n.game_id, n.pistol, n.choice
)
SELECT choice, COUNT(*) AS times, AVG(won_next) AS next_round_win_rate,
       AVG(won_of_3) AS rounds_won_of_next_3
FROM results
GROUP BY choice
ORDER BY choice;
