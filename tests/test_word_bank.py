# -*- coding: utf-8 -*-
import json
import os

import pytest

import word_bank

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORDS_PATH = os.path.join(HERE, "words.json")


def test_words_json_valid():
    with open(WORDS_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert len(data) >= 4000, "词库必须不少于 4000 对"

    seen = set()
    for item in data:
        assert isinstance(item, dict)
        cat = item["category"]
        civilian = item["civilian"]
        undercover = item["undercover"]
        assert cat and civilian and undercover, "类别/词条不能为空"
        assert civilian != undercover, "平民词与卧底词不能相同"
        key = tuple(sorted((civilian, undercover)))
        assert key not in seen, "存在重复词对: %s / %s" % (civilian, undercover)
        seen.add(key)

    # 类别覆盖
    categories = {item["category"] for item in data}
    assert len(categories) >= 10, "词库应覆盖多类别"


def test_undercover_count_rules():
    with pytest.raises(ValueError):
        word_bank.undercover_count(3)
    assert word_bank.undercover_count(4) == 1
    assert word_bank.undercover_count(5) == 1
    assert word_bank.undercover_count(6) == 1
    assert word_bank.undercover_count(7) == 2
    assert word_bank.undercover_count(8) == 2
    assert word_bank.undercover_count(9) == 2
    assert word_bank.undercover_count(10) == 3
    assert word_bank.undercover_count(12) == 3


def test_assign_roles():
    ids = ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j"]
    uc = word_bank.assign_roles(ids, 2)
    assert len(uc) == 2
    assert uc.issubset(set(ids))
    # 多次分配结果应落在合法范围
    for _ in range(20):
        assert len(word_bank.assign_roles(ids, 3)) == 3


def test_pick_pair():
    words = word_bank.load_words()
    cat, c, u = word_bank.pick_pair(words)
    assert cat and c and u and c != u
