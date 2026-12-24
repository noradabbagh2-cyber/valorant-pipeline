import csv
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
import pipeline

MAP_KEY = ["Tournament", "Stage", "Match Type", "Match Name", "Map"]


class RawFiles:
    """Builds tiny, made-up copies of the three raw files."""

    def __init__(self, folder):
        self.folder = folder
        self.ids, self.scores, self.rounds, self.economy = [], [], [], []

    def add_map(self, game_id, winners, score, map_name="Ascent", match_id=1, name="Red vs Blue",
                buys=None):
        """winners is a string with one letter per round: A for Red, B for Blue.
        buys is {(round, team): buy type}; every other row is a Full Buy."""
        key = ["Cup", "Playoffs", "Final", name, map_name]
        self.ids.append(key + [match_id, game_id])
        # Red always starts on attack.
        first, second = winners[:12], winners[12:24]
        sides = [first.count("A"), second.count("A"), second.count("B"), first.count("B")]
        self.scores.append(key + ["Red", score[0], "Blue", score[1]] + sides)
        for number, letter in enumerate(winners, start=1):
            for team, side in [("Red", "A"), ("Blue", "B")]:
                outcome = "Win" if side == letter else "Loss"
                self.rounds.append(key + [number, team, "Elimination", outcome])
                buy = (buys or {}).get((number, team), "Full Buy")
                self.economy.append(key + [number, team, "20000.0", buy])

    def load(self, conn):
        for name, header, rows in [
            (pipeline.IDS, ["Match ID", "Game ID"], self.ids),
            (pipeline.SCORES, ["Team A", "Team A Score", "Team B", "Team B Score"] + pipeline.SIDE_SCORES, self.scores),
            (pipeline.ROUNDS, ["Round Number", "Team", "Method", "Outcome"], self.rounds),
            (pipeline.ECONOMY, ["Round Number", "Team", "Loadout Value", "Type"], self.economy),
        ]:
            path = self.folder / "vct_2024" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", newline="") as file:
                csv.writer(file).writerows([MAP_KEY + header] + rows)
        return pipeline.run(conn, self.folder, [2024])


@pytest.fixture
def raw(tmp_path):
    return RawFiles(tmp_path)


@pytest.fixture
def conn():
    connection = sqlite3.connect(":memory:")
    yield connection
    connection.close()
