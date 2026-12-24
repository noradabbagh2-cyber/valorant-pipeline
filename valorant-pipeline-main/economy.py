"""Should teams force buy after losing pistol?   Usage: python economy.py

"Force" means the dataset did not label the buy an Eco, so the team's combined
loadout was above 10,000 credits.
"""
import argparse
import sqlite3
from pathlib import Path

HERE = Path(__file__).parent


def buy_table(conn):
    return conn.execute((HERE / "economy.sql").read_text()).fetchall()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Force buy or save after losing pistol")
    parser.add_argument("--db", default=HERE / "valorant.db")
    connection = sqlite3.connect(parser.parse_args().db)
    covered, total = connection.execute(
        "SELECT (SELECT COUNT(DISTINCT game_id) FROM economy), (SELECT COUNT(*) FROM maps)"
    ).fetchone()
    print(f"Maps with economy data: {covered} of {total}\n")
    print("choice   times   won next round   rounds won of next 3")
    for choice, times, next_rate, of_three in buy_table(connection):
        print(f"{choice:<6} {times:>7} {next_rate:>16.1%} {of_three:>22.2f}")
