# -*- coding: utf-8 -*-
"""词库加载与角色/卧底数规则（纯逻辑，便于单元测试）。"""

import json
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_WORDS_PATH = os.path.join(HERE, "words.json")


def load_words(path=DEFAULT_WORDS_PATH):
    """加载本地 JSON 词库，返回 [(category, civilian, undercover), ...]。"""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return [(d["category"], d["civilian"], d["undercover"]) for d in data]


def undercover_count(num_players):
    """按人数规则返回卧底数。

    规则：<=6 人 -> 1 个；7~9 人 -> 2 个；>9 人 -> 3 个。
    """
    if num_players < 4:
        raise ValueError("至少需要 4 人才能开始游戏")
    if num_players <= 6:
        return 1
    if num_players <= 9:
        return 2
    return 3


def pick_pair(words):
    """从词库中随机抽取一对词，返回 (category, civilian, undercover)。"""
    category, civilian, undercover = random.choice(words)
    return category, civilian, undercover


def assign_roles(player_ids, undercover_num):
    """随机选择 undercover_num 个玩家作为卧底，返回 set。"""
    ids = list(player_ids)
    random.shuffle(ids)
    return set(ids[:undercover_num])
