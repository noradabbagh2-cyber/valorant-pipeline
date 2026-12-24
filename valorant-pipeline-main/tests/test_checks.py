from checks import check_map, check_rounds, valid_final_score


def test_normal_win():
    assert valid_final_score(13, 9)


def test_overtime_must_be_won_by_two():
    assert valid_final_score(15, 13)
    assert not valid_final_score(14, 13)


def test_unfinished_map_is_rejected():
    assert not valid_final_score(11, 7)


def test_13_12_is_impossible_in_either_order():
    assert not valid_final_score(13, 12)
    assert not valid_final_score(12, 13)
    assert valid_final_score(12, 14)


def test_map_needs_two_different_teams():
    assert check_map("Red vs Red", "Red", "Red", 13, 5) == "both teams are the same"
    assert check_map("Red vs Blue", "Red", "", 13, 5) == "missing team name"
    assert check_map("Red vs Blue", "Red", "Blue", 13, 5) is None


def test_wrong_team_name_is_caught():
    assert check_map("NRG vs LOUD", "Mega Minors", "LOUD", 13, 5) == "teams do not fit the match name"


def test_missing_round_is_caught():
    rounds = [(n, "Red") for n in range(1, 15) if n != 7]
    assert check_rounds("Red", "Blue", 13, 0, rounds) == "round numbers are missing"


def test_round_winners_must_match_the_score_not_just_the_total():
    rounds = [(n, "Red" if n <= 12 else "Blue") for n in range(1, 19)]
    assert check_rounds("Red", "Blue", 13, 5, rounds) == "round winners do not match final score"
