CREATE TABLE IF NOT EXISTS teams (
  team_id   INTEGER PRIMARY KEY,
  team_name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS matches (
  match_id   INTEGER PRIMARY KEY,
  year       INTEGER NOT NULL,
  tournament TEXT NOT NULL,
  match_name TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS maps (
  game_id   INTEGER PRIMARY KEY,
  match_id  INTEGER NOT NULL REFERENCES matches(match_id),
  map_name  TEXT NOT NULL,
  team_a_id INTEGER NOT NULL REFERENCES teams(team_id),
  team_b_id INTEGER NOT NULL REFERENCES teams(team_id),
  score_a   INTEGER NOT NULL,
  score_b   INTEGER NOT NULL,
  team_a_first_side TEXT CHECK (team_a_first_side IN ('attack', 'defense'))
);
CREATE TABLE IF NOT EXISTS rounds (
  game_id        INTEGER NOT NULL REFERENCES maps(game_id),
  round_number   INTEGER NOT NULL,
  winner_team_id INTEGER NOT NULL REFERENCES teams(team_id),
  method         TEXT,
  PRIMARY KEY (game_id, round_number)
);
CREATE TABLE IF NOT EXISTS economy (
  game_id       INTEGER NOT NULL,
  round_number  INTEGER NOT NULL,
  team_id       INTEGER NOT NULL REFERENCES teams(team_id),
  loadout_value INTEGER NOT NULL,
  buy_type      TEXT NOT NULL,
  PRIMARY KEY (game_id, round_number, team_id),
  FOREIGN KEY (game_id, round_number) REFERENCES rounds(game_id, round_number)
);
CREATE TABLE IF NOT EXISTS rejected_rows (
  source_file TEXT NOT NULL,
  row_key     TEXT NOT NULL,
  reason      TEXT NOT NULL
);
