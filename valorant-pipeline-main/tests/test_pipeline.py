import pytest

import analyze
import economy
import pipeline

TABLES = ["teams", "matches", "maps", "rounds", "economy", "rejected_rows"]


def dump(conn):
    return {t: conn.execute(f"SELECT * FROM {t}").fetchall() for t in TABLES}


def reasons(conn):
    return dict(conn.execute("SELECT reason, COUNT(*) FROM rejected_rows GROUP BY reason"))


def test_running_twice_changes_nothing(raw, conn):
    raw.add_map(10, "A" * 13, (13, 0))
    raw.add_map(11, "A" * 5, (13, 5), "Bind")  # a bad map, so rejected_rows is covered too
    raw.load(conn)
    first = dump(conn)
    raw.load(conn)
    assert dump(conn) == first
    assert len(first["maps"]) == 1 and len(first["rounds"]) == 13


def test_bad_map_is_recorded_with_its_rounds(raw, conn):
    raw.add_map(10, "A" * 12, (13, 0))
    raw.load(conn)
    assert dump(conn)["maps"] == []
    assert reasons(conn) == {"rounds do not add up to final score": 1, "its map was rejected": 1 + 12 + 24}


def test_total_rows_and_repeated_game_ids_are_rejected(raw, conn):
    raw.add_map(10, "A" * 13, (13, 0))
    raw.ids.append(raw.ids[0])
    raw.scores.append(raw.scores[0][:4] + ["All Maps"] + raw.scores[0][5:])
    raw.load(conn)
    assert len(dump(conn)["maps"]) == 1
    assert reasons(conn) == {"repeated Game ID": 1, "All Maps total row, not a real map": 1}


def test_every_row_read_is_loaded_or_rejected(raw, conn):
    raw.add_map(10, "A" * 13, (13, 0))
    raw.add_map(11, "B" * 13, (0, 12), "Bind")
    raw.add_map(12, "", (13, 4), "Haven")
    raw.rounds.append(raw.rounds[0])
    raw.economy.append(raw.economy[0])
    read = raw.load(conn)
    loaded = dump(conn)
    rejected = dict(conn.execute("SELECT source_file, COUNT(*) FROM rejected_rows GROUP BY 1"))
    for source, table in [(pipeline.IDS, "maps"), (pipeline.SCORES, "maps"),
                          (pipeline.ROUNDS, "rounds"), (pipeline.ECONOMY, "economy")]:
        assert len(loaded[table]) + rejected[source] == read[source]


def test_unplayed_decider_is_labelled(raw, conn):
    raw.add_map(1, "A" * 13, (13, 0), "Ascent")
    raw.add_map(2, "A" * 13, (13, 0), "Bind")
    raw.ids.append(raw.ids[0][:4] + ["Haven", 1, 3])  # map 3 of a series won 2-0
    raw.load(conn)
    assert reasons(conn) == {"map never played, series already won": 1}


def test_mega_minors_is_loaded_as_nrg(raw, conn):
    raw.add_map(1, "A" * 13, (13, 0), name="NRG vs Blue")
    for rows, column in [(raw.scores, 5), (raw.rounds, 6), (raw.economy, 6)]:
        for row in rows:
            if row[column] == "Red":
                row[column] = "Mega Minors"
    raw.load(conn)
    assert conn.execute("SELECT team_name FROM teams ORDER BY 1").fetchall() == [("Blue",), ("NRG",)]
    assert reasons(conn) == {}


def test_halftime_query(raw, conn):
    raw.add_map(1, "A" * 9 + "B" * 3 + "A" * 4, (13, 3), "Ascent")   # 9-3, holds
    raw.add_map(2, "A" * 9 + "B" * 3 + "B" * 10, (9, 13), "Bind")    # 9-3, thrown
    raw.add_map(3, "B" * 8 + "A" * 4 + "B" * 5, (4, 13), "Haven")    # 8-4, holds
    raw.add_map(4, "AB" * 6 + "A" * 7, (13, 6), "Split")             # 6-6, left out
    raw.load(conn)
    rows = analyze.halftime_table(conn)
    assert rows == [("8-4", 1, 0, 0.0), ("9-3", 2, 1, 0.5)]
    assert analyze.is_cursed(rows)


def test_wilson_interval_matches_a_known_value():
    assert analyze.wilson(10, 100) == pytest.approx((0.0552, 0.1744), abs=1e-3)


def test_force_buy_query(raw, conn):
    # Round 13 is left out of both maps because Red already has more than 9.
    # Blue loses pistol, forces round 2, wins rounds 2 and 3 but not 4.
    raw.add_map(1, "ABB" + "A" * 12, (13, 2), "Ascent", buys={(2, "Blue"): "Half Buy"})
    # Blue loses pistol, saves round 2, wins only round 3.
    raw.add_map(2, "AAB" + "A" * 11, (13, 1), "Bind", buys={(2, "Blue"): "Eco"})
    raw.load(conn)
    assert economy.buy_table(conn) == [("Eco", 1, 0.0, 1.0), ("Force", 1, 1.0, 2.0)]


def test_whole_numbers_with_rounding_noise_are_read():
    assert pipeline.to_int("16100.000000000002") == 16100
    assert pipeline.to_int("13.0") == 13
    assert pipeline.to_int("12.5") is None
    assert pipeline.to_int("") is None
