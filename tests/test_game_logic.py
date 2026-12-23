# -*- coding: utf-8 -*-
from game_state import Player, tally_votes, check_win


def _p(pid, role, eliminated=False):
    return Player(id=pid, name=pid, role=role, is_eliminated=eliminated)


def test_tally_votes_single_winner():
    votes = {"a": "c", "b": "c", "c": "a", "d": None}
    max_count, top = tally_votes(votes)
    assert max_count == 2
    assert top == ["c"]


def test_tally_votes_tie():
    votes = {"a": "c", "b": "c", "c": "a", "d": "a"}
    max_count, top = tally_votes(votes)
    assert max_count == 2
    assert set(top) == {"a", "c"}


def test_tally_votes_all_abstain():
    votes = {"a": None, "b": None, "c": None}
    max_count, top = tally_votes(votes)
    assert max_count == 0
    assert top == []


def test_tally_votes_empty():
    assert tally_votes({}) == (0, [])


def test_check_win_civilian():
    # 卧底全部出局 -> 平民胜
    players = [_p("a", "civilian"), _p("b", "civilian"), _p("c", "undercover", True)]
    assert check_win(players) == "civilian"


def test_check_win_undercover_equal():
    # 卧底数 == 平民数 -> 卧底胜
    players = [_p("a", "civilian"), _p("b", "undercover")]
    assert check_win(players) == "undercover"


def test_check_win_undercover_more():
    # 卧底数 > 平民数 -> 卧底胜
    players = [_p("a", "civilian"), _p("b", "undercover"), _p("c", "undercover")]
    assert check_win(players) == "undercover"


def test_check_win_none():
    players = [_p("a", "civilian"), _p("b", "civilian"), _p("c", "undercover")]
    assert check_win(players) is None
