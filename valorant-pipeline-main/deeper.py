"""Is 9-3 lost more than it should be, and what explains it?   Usage: python deeper.py"""
import argparse
import math
import sqlite3
from collections import defaultdict
from pathlib import Path

import numpy as np

from analyze import wilson

HERE = Path(__file__).parent


def coin_flip_rate(lead):
    """How often a halftime lead is lost if every later round is 50-50.

    Rounds 13 to 24 are 12 flips. The trailing team has 12 - lead rounds, so it
    needs `lead` more to reach 12-12, where overtime is another coin flip.
    """
    ahead = sum(math.comb(12, wins) for wins in range(lead + 1, 13))
    return (ahead + math.comb(12, lead) / 2) / 2**12


def trend_rate(groups, target):
    """What the other halftime scores predict for `target`.

    groups is {lead: (maps, comebacks)}. Fits a logistic curve, where each extra
    round of lead shifts the log-odds by the same amount, without using `target`.
    Returns (rate, low, high) with a 95% interval for the curve.
    """
    leads = [lead for lead in groups if lead != target]
    x = np.array([[1.0, lead - target] for lead in leads])
    maps, comebacks = np.array([groups[lead] for lead in leads], dtype=float).T
    beta = np.zeros(2)
    for _ in range(50):
        p = 1 / (1 + np.exp(-x @ beta))
        information = x.T @ (x * (maps * p * (1 - p))[:, None])
        beta += np.linalg.solve(information, x.T @ (comebacks - maps * p))
    error = 1.96 * math.sqrt(np.linalg.inv(information)[0, 0])
    return tuple(1 / (1 + math.exp(-value)) for value in (beta[0], beta[0] - error, beta[0] + error))


def elo_before_each_map(maps, k=24):
    """{(game_id, team_id): chance to win}, judged only on earlier maps.

    maps is a list of (game_id, team_a, team_b, score_a, score_b) in playing order.
    """
    rating, chances = defaultdict(lambda: 1500.0), {}
    for game_id, a, b, score_a, score_b in maps:
        chance_a = 1 / (1 + 10 ** ((rating[b] - rating[a]) / 400))
        chances[game_id, a], chances[game_id, b] = chance_a, 1 - chance_a
        change = k * ((score_a > score_b) - chance_a)
        rating[a] += change
        rating[b] -= change
    return chances


def tally(pairs):
    """[(group, comeback), ...] -> {group: (maps, comebacks)}"""
    totals = defaultdict(lambda: [0, 0])
    for group, comeback in pairs:
        totals[group][0] += 1
        totals[group][1] += comeback
    return {group: tuple(total) for group, total in sorted(totals.items())}


def show(title, groups):
    print(f"\n{title}")
    for group, (maps, comebacks) in groups.items():
        low, high = wilson(comebacks, maps)
        print(f"  {group!s:<22} {comebacks:>4} of {maps:<5} {comebacks / maps:>6.1%}   ({low:.1%} to {high:.1%})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="What explains 9-3 comebacks?")
    parser.add_argument("--db", default=HERE / "valorant.db")
    conn = sqlite3.connect(parser.parse_args().db)
    rows = conn.execute((HERE / "leads.sql").read_text()).fetchall()

    groups = tally((lead, comeback) for _, _, lead, comeback, _, _ in rows)
    print("score    actual   coin flip   predicted by the other scores")
    for lead, (maps, comebacks) in groups.items():
        rate, low, high = trend_rate(groups, lead)
        print(f"{lead:>2}-{12 - lead:<4} {comebacks / maps:>7.1%} {coin_flip_rate(lead):>10.1%}"
              f"   {rate:>7.1%} ({low:.1%} to {high:.1%})")

    nine = [row for row in rows if row[2] == 9]
    show("9-3 lost, by the side the leader started on", tally((r[4], r[3]) for r in nine))
    show("9-3 lost, by map", tally((r[1], r[3]) for r in nine))

    chances = elo_before_each_map(conn.execute(
        "SELECT game_id, team_a_id, team_b_id, score_a, score_b FROM maps ORDER BY game_id"))

    def strength(row):
        chance = chances[row[0], row[5]]
        return "1 underdog (<45%)" if chance < 0.45 else "2 even" if chance <= 0.55 else "3 favorite (>55%)"

    show("9-3 lost, by how strong the leader was before the map", tally((strength(r), r[3]) for r in nine))
    show("Any lead lost, by how strong the leader was", tally((strength(r), r[3]) for r in rows))
    show("Any lead lost, by the side the leader started on", tally((r[4], r[3]) for r in rows))

    attack, total = conn.execute("""
        SELECT SUM((r.winner_team_id = m.team_a_id)
                   = ((m.team_a_first_side = 'attack') = (r.round_number <= 12))), COUNT(*)
        FROM rounds r JOIN maps m ON m.game_id = r.game_id
        WHERE r.round_number <= 24 AND m.team_a_first_side IS NOT NULL""").fetchone()
    print(f"\nAttack wins {attack / total:.1%} of all rounds before overtime")
    # After 9-3 the leader needs 4 more, so rounds 13 to 16 are always played.
    ids = {r[0]: r[5] for r in nine}
    early = [w != ids[g] for g, w in conn.execute(
        "SELECT game_id, winner_team_id FROM rounds WHERE round_number BETWEEN 13 AND 16") if g in ids]
    print(f"Teams down 3-9 win {sum(early) / len(early):.1%} of rounds 13 to 16")
