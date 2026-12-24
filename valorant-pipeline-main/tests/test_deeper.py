import pytest

import deeper
from checks import first_side


def test_coin_flip_rate():
    # From 0-12 the trailing team must win 12 flips in a row, then overtime.
    assert deeper.coin_flip_rate(12) == 0.5**13
    assert deeper.coin_flip_rate(6) == 0.5
    assert deeper.coin_flip_rate(9) == pytest.approx(189 / 4096)


def test_trend_ignores_the_target_and_recovers_a_known_curve():
    # Odds halve with each extra round: 1/1, 1/2, 1/4, 1/8.
    groups = {7: (2000, 1000), 8: (3000, 1000), 9: (10, 10), 10: (9000, 1000)}
    assert deeper.trend_rate(groups, 9)[0] == pytest.approx(0.2)


def test_elo_uses_only_earlier_maps():
    chances = deeper.elo_before_each_map([(1, "x", "y", 13, 5), (2, "x", "y", 5, 13)])
    assert chances[1, "x"] == 0.5
    assert chances[2, "x"] > 0.5


def test_first_side():
    assert first_side(9, 3, 9, 4, 5, 3) == "attack"
    assert first_side(9, 3, 4, 9, 3, 5) == "defense"
    assert first_side(6, 6, 6, 6, 6, 6) is None
    with pytest.raises(ValueError):
        first_side(9, 3, 8, 5, 5, 4)
