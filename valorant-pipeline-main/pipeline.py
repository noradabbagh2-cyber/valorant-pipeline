"""Load the raw VCT files into valorant.db.   Usage: python pipeline.py

Every raw row is either loaded or written to rejected_rows with a reason.
Each run rebuilds the tables inside one transaction, so running it twice gives
the same database, and a crash halfway leaves the previous one untouched.
"""
import argparse
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

from checks import check_map, check_rounds, first_side

HERE = Path(__file__).parent
YEARS = [2024, 2025, 2026]
IDS = "ids/tournaments_stages_matches_games_ids.csv"
SCORES = "matches/maps_scores.csv"
ROUNDS = "matches/win_loss_methods_round_number.csv"
ECONOMY = "matches/eco_rounds.csv"

# Wrong names in the source. Every "Mega Minors" map has "NRG" in its Match Name.
TEAM_FIXES = {"Mega Minors": "NRG"}

# The scores and rounds files have no Game ID, so these columns identify a map.
KEY = ["year", "Tournament", "Stage", "Match Type", "Match Name", "Map"]

SIDE_SCORES = ["Team A Attacker Score", "Team A Defender Score",
               "Team B Attacker Score", "Team B Defender Score"]


def read_years(raw, filename, columns, years):
    """Read one file for every year, as text, keeping only the columns we use."""
    frames = []
    for year in years:
        path = Path(raw) / f"vct_{year}" / filename
        # keep_default_na=False: otherwise pandas reads a team called "NA" as missing
        frame = pd.read_csv(path, dtype=str, keep_default_na=False)
        missing = [c for c in columns if c not in frame.columns]
        if missing:
            raise SystemExit(f"{path}: missing columns {missing}. Found {list(frame.columns)}")
        frame = frame[columns].apply(lambda column: column.str.strip())
        for column in {"Team", "Team A", "Team B"} & set(columns):
            frame[column] = frame[column].replace(TEAM_FIXES)
        frame.insert(0, "year", year)
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)


def to_int(text):
    """'13' or '13.0' -> 13. Anything that is not a whole number -> None.

    The source has values like 16100.000000000002, so allow tiny rounding errors.
    """
    try:
        number = float(text)
        return round(number) if abs(number - round(number)) < 1e-6 else None
    except (ValueError, OverflowError):
        return None


def key_text(key):
    return " | ".join(str(part) for part in key)


def reject(conn, source, keys, reason):
    conn.executemany(
        "INSERT INTO rejected_rows VALUES (?, ?, ?)",
        [(source, key, reason) for key in keys],
    )


def load_teams(conn, scores):
    names = sorted((set(scores["Team A"]) | set(scores["Team B"])) - {""})
    conn.executemany("INSERT INTO teams (team_name) VALUES (?)", [(n,) for n in names])
    return dict(conn.execute("SELECT team_name, team_id FROM teams"))


def load_matches(conn, ids):
    """Load matches. Returns {map key: [(match_id, game_id), ...]}."""
    matches, games, seen = {}, defaultdict(list), set()
    for row in ids.itertuples(index=False, name=None):
        key, match_id, game_id = row[:6], to_int(row[6]), to_int(row[7])
        label = f"{key_text(key)} | game {row[7]}"
        if key[5] == "All Maps":
            reject(conn, IDS, [label], "All Maps total row, not a real map")
        elif match_id is None or game_id is None:
            reject(conn, IDS, [label], "missing Match ID or Game ID")
        elif game_id in seen:
            reject(conn, IDS, [label], "repeated Game ID")
        else:
            seen.add(game_id)
            matches.setdefault(match_id, (match_id, key[0], key[1], key[4]))
            games[key].append((match_id, game_id))
    conn.executemany("INSERT INTO matches VALUES (?, ?, ?, ?)", matches.values())
    return games


def read_rounds(conn, rounds):
    """Group round wins by map key: {key: [(round_number, winner, method), ...]}."""
    wins, seen = defaultdict(list), set()
    for row in rounds[rounds["Outcome"] == "Win"].itertuples(index=False, name=None):
        key, number, winner, method = row[:6], to_int(row[6]), row[7], row[8]
        label = f"{key_text(key)} | round {row[6]}"
        if number is None:
            reject(conn, ROUNDS, [label], "round number is not a number")
        elif (key, number, winner) in seen:
            reject(conn, ROUNDS, [label], "repeated round")
        else:
            seen.add((key, number, winner))
            wins[key].append((number, winner, method or None))
    # Each round is stored twice, once per team. "Loss" is the mirror of "Win"
    # and carries nothing new, so it is skipped. Any other value is a bad row.
    other = rounds[~rounds["Outcome"].isin(["Win", "Loss"])]
    labels = [f"{key_text(r[:6])} | round {r[6]}" for r in other.itertuples(index=False, name=None)]
    reject(conn, ROUNDS, labels, "Outcome is not Win or Loss")
    return wins


def load_maps_and_rounds(conn, scores, games, wins, team_ids):
    """Check each map together with its rounds, then load both or reject both.

    Returns {map key: game_id} for the maps that were loaded.
    """
    key_counts = Counter(scores[KEY].itertuples(index=False, name=None))
    loaded = {}
    series_wins = defaultdict(Counter)  # {match_id: {team: maps won}}
    for row in scores.itertuples(index=False, name=None):
        key, team_a, team_b = row[:6], row[6], row[8]
        score_a, score_b = to_int(row[7]), to_int(row[9])
        found = games.get(key, [])
        map_rounds = wins.get(key, [])
        if found and score_a is not None and score_b is not None:
            series_wins[found[0][0]][team_a if score_a > score_b else team_b] += 1

        if key[5] == "All Maps":
            reason = "All Maps total row, not a real map"
        elif key_counts[key] > 1 or len(found) > 1:
            reason = "same map listed more than once, cannot tell which is which"
        elif not found:
            reason = "no Game ID for this map"
        else:
            reason = check_map(key[4], team_a, team_b, score_a, score_b) or check_rounds(
                team_a, team_b, score_a, score_b, [(n, w) for n, w, _ in map_rounds]
            )
        if not reason:
            half = Counter(w for n, w, _ in map_rounds if n <= 12)
            try:
                side = first_side(half[team_a], half[team_b], *map(to_int, row[10:14]))
            except ValueError as error:
                reason = str(error)
        if reason:
            reject(conn, SCORES, [key_text(key)], reason)
            continue

        match_id, game_id = found[0]
        loaded[key] = game_id
        conn.execute(
            "INSERT INTO maps VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (game_id, match_id, key[5], team_ids[team_a], team_ids[team_b], score_a, score_b, side),
        )
        conn.executemany(
            "INSERT INTO rounds VALUES (?, ?, ?, ?)",
            [(game_id, n, team_ids[w], method) for n, w, method in map_rounds],
        )

    series_length = Counter(match for map_games in games.values() for match, _ in map_games)
    for key, map_games in games.items():
        if key in loaded:
            continue
        for match_id, game_id in map_games:
            if key in key_counts:
                reason = "its map was rejected"
            elif max(series_wins[match_id].values(), default=0) > series_length[match_id] / 2:
                reason = "map never played, series already won"
            else:
                reason = "no score for this Game ID"
            reject(conn, IDS, [f"{key_text(key)} | game {game_id}"], reason)
    for key, map_rounds in wins.items():
        if key not in loaded:
            labels = [f"{key_text(key)} | round {n}" for n, _, _ in map_rounds]
            reason = "its map was rejected" if key in key_counts else "no score for this map"
            reject(conn, ROUNDS, labels, reason)
    return loaded


def load_economy(conn, economy, loaded, team_ids):
    """Load what each team spent each round. Rows must point at a loaded round."""
    known_rounds = set(conn.execute("SELECT game_id, round_number FROM rounds"))
    seen, good = set(), []
    for row in economy.itertuples(index=False, name=None):
        key, number, team, value, buy_type = row[:6], to_int(row[6]), row[7], to_int(row[8]), row[9]
        game_id = loaded.get(key)
        if game_id is None:
            reason = "its map was rejected"
        elif (game_id, number) not in known_rounds:
            reason = "no such round on this map"
        elif team not in key[4].split(" vs "):
            reason = "team not on the map"
        elif value is None or not buy_type:
            reason = "missing loadout value or buy type"
        elif (game_id, number, team) in seen:
            reason = "repeated economy row"
        else:
            seen.add((game_id, number, team))
            good.append((game_id, number, team_ids[team], value, buy_type))
            continue
        reject(conn, ECONOMY, [f"{key_text(key)} | round {row[6]} | {team}"], reason)
    conn.executemany("INSERT INTO economy VALUES (?, ?, ?, ?, ?)", good)


def run(conn, raw=HERE / "raw", years=YEARS):
    ids = read_years(raw, IDS, KEY[1:] + ["Match ID", "Game ID"], years)
    scores = read_years(
        raw, SCORES, KEY[1:] + ["Team A", "Team A Score", "Team B", "Team B Score"] + SIDE_SCORES, years
    )
    rounds = read_years(raw, ROUNDS, KEY[1:] + ["Round Number", "Team", "Method", "Outcome"], years)
    economy = read_years(
        raw, ECONOMY, KEY[1:] + ["Round Number", "Team", "Loadout Value", "Type"], years
    )

    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript((HERE / "schema.sql").read_text())
    if "team_a_first_side" not in [c[1] for c in conn.execute("PRAGMA table_info(maps)")]:
        raise SystemExit("valorant.db has an older layout. Delete it and run again.")
    with conn:  # commit if everything works, roll back if anything fails
        for table in ["economy", "rounds", "maps", "matches", "teams", "rejected_rows"]:
            conn.execute(f"DELETE FROM {table}")
        team_ids = load_teams(conn, scores)
        games = load_matches(conn, ids)
        wins = read_rounds(conn, rounds)
        loaded = load_maps_and_rounds(conn, scores, games, wins, team_ids)
        load_economy(conn, economy, loaded, team_ids)
    return {
        IDS: len(ids),
        SCORES: len(scores),
        ROUNDS: int((rounds["Outcome"] != "Loss").sum()),  # one row per round, not two
        ECONOMY: len(economy),
    }


def report(conn, read):
    counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
              for t in ["teams", "matches", "maps", "rounds", "economy", "rejected_rows"]}
    print("Rows in tables:", counts)
    rejected = dict(conn.execute("SELECT source_file, COUNT(*) FROM rejected_rows GROUP BY 1"))
    print("\nEvery row read is loaded or rejected:")
    for source, table in [(IDS, "maps"), (SCORES, "maps"), (ROUNDS, "rounds"), (ECONOMY, "economy")]:
        bad = rejected.get(source, 0)
        status = "ok" if counts[table] + bad == read[source] else "DOES NOT ADD UP"
        print(f"  {source}: {read[source]} read = {counts[table]} loaded + {bad} rejected ({status})")
    print("\nMaps per year:", conn.execute(
        "SELECT year, COUNT(*) FROM maps JOIN matches USING (match_id) GROUP BY year").fetchall())
    print("\nRejected rows:")
    for source, reason, count in conn.execute(
        "SELECT source_file, reason, COUNT(*) FROM rejected_rows GROUP BY 1, 2 ORDER BY 1, 3 DESC"
    ):
        print(f"  {count:>6}  {source}: {reason}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Load raw VCT files into SQLite")
    parser.add_argument("--raw", default=HERE / "raw")
    parser.add_argument("--db", default=HERE / "valorant.db")
    parser.add_argument("--years", type=int, nargs="+", default=YEARS)
    args = parser.parse_args()
    connection = sqlite3.connect(args.db)
    report(connection, run(connection, args.raw, args.years))
    connection.close()
