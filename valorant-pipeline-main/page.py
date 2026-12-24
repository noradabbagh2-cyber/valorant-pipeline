"""Build docs/index.html from docs/page.template and valorant.db.   Usage: python page.py"""
import argparse
import json
import sqlite3
from pathlib import Path

from analyze import halftime_table
from deeper import coin_flip_rate, elo_before_each_map

HERE = Path(__file__).parent


def page_data(conn):
    """One short record per map with a halftime leader, plus the coin flip rates.

    Record: [lead, leader lost, leader strength 0-2, leader started on attack, year,
             and for lost leads only: leader, opponent, final score, map, tournament]
    """
    chances = elo_before_each_map(conn.execute(
        "SELECT game_id, team_a_id, team_b_id, score_a, score_b FROM maps ORDER BY game_id"))
    details = {row[0]: row[1:] for row in conn.execute("""
        SELECT game_id, year, tournament, team_a_id, a.team_name, b.team_name,
               MAX(score_a, score_b) || '-' || MIN(score_a, score_b)
        FROM maps JOIN matches USING (match_id)
        JOIN teams a ON a.team_id = team_a_id JOIN teams b ON b.team_id = team_b_id""")}
    records = []
    for game, map_name, lead, lost, side, leader in conn.execute((HERE / "leads.sql").read_text()):
        chance = chances[game, leader]
        strength = 0 if chance < 0.45 else 1 if chance <= 0.55 else 2
        year, tournament, team_a, name_a, name_b, score = details[game]
        record = [lead, lost, strength, int(side == "attack"), year]
        if lost:
            names = (name_a, name_b) if leader == team_a else (name_b, name_a)
            record += [*names, score, map_name, tournament]
        records.append(record)
    return {"maps": records, "flip": {lead: coin_flip_rate(lead) for lead in range(7, 13)}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build the interactive page")
    parser.add_argument("--db", default=HERE / "valorant.db")
    connection = sqlite3.connect(parser.parse_args().db)
    data = page_data(connection)
    for halftime, maps, comebacks, _ in halftime_table(connection):  # must match the SQL answer
        same = [r for r in data["maps"] if r[0] == int(halftime.split("-")[0])]
        assert (len(same), sum(r[1] for r in same)) == (maps, comebacks), halftime
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    template = (HERE / "docs" / "page.template").read_text(encoding="utf-8")
    (HERE / "docs" / "index.html").write_text(template.replace("/*DATA*/null", text), encoding="utf-8")
    print("Wrote docs/index.html")
