# -*- coding: utf-8 -*-
import asyncio
import json

import game_state
from game_state import GameRoom, LOBBY, PLAYING, VOTING


class FakeWS:
    def __init__(self):
        self.sent = []

    async def send_text(self, data):
        self.sent.append(json.loads(data))

    def messages(self, mtype):
        return [m for m in self.sent if m["type"] == mtype]


async def join_n(room, n):
    players = []
    for i in range(n):
        ws = FakeWS()
        pid = await room.handle_join(ws, "p%d" % i, None)
        players.append((pid, ws))
    return players


def _patch_timers():
    game_state.VOTE_SECONDS = 0.05
    game_state.OVERLAY_SECONDS = 0.05


def test_start_assigns_roles():
    async def run():
        room = GameRoom()
        players = await join_n(room, 4)
        assert room._can_start() is True

        await room.handle_start(players[0][0])
        assert room.phase == PLAYING

        roles = [p.role for p in room.players.values()]
        assert roles.count("undercover") == 1
        assert roles.count("civilian") == 3

        # 每个玩家只收到自己的词条，且不泄露身份
        for pid, ws in players:
            msgs = ws.messages("game_started")
            assert len(msgs) == 1
            assert msgs[0]["word"] == room.players[pid].word
            assert "role" not in msgs[0]

    asyncio.run(run())


def test_undercover_count_by_player_count():
    async def run():
        for n, expected in [(4, 1), (6, 1), (7, 2), (9, 2), (10, 3)]:
            room = GameRoom()
            players = await join_n(room, n)
            await room.handle_start(players[0][0])
            roles = [p.role for p in room.players.values()]
            assert roles.count("undercover") == expected

    asyncio.run(run())


def test_new_player_rejected_during_game():
    async def run():
        room = GameRoom()
        players = await join_n(room, 4)
        await room.handle_start(players[0][0])

        ws = FakeWS()
        pid = await room.handle_join(ws, "late", None)
        assert pid is None
        assert any(m["type"] == "error" and m["message"] == "游戏已在进行" for m in ws.sent)

    asyncio.run(run())


def test_end_round_resets_to_lobby():
    async def run():
        room = GameRoom()
        players = await join_n(room, 4)
        await room.handle_start(players[0][0])
        assert room.phase == PLAYING

        await room.handle_end_round(players[0][0])
        assert room.phase == LOBBY
        assert all(p.role is None for p in room.players.values())
        assert all(not p.is_eliminated for p in room.players.values())
        # 新玩家可加入
        ws = FakeWS()
        pid = await room.handle_join(ws, "new", None)
        assert pid is not None

    asyncio.run(run())


def test_vote_eliminate_civilian_continues():
    _patch_timers()

    async def run():
        room = GameRoom()
        players = await join_n(room, 4)
        await room.handle_start(players[0][0])

        civilian_pid = [pid for pid, p in room.players.items() if p.role == "civilian"][0]
        await room.handle_enter_voting(players[0][0])
        assert room.phase == VOTING

        # 所有人投平民（该平民投别人）
        for pid, ws in players:
            target = civilian_pid if pid != civilian_pid else players[0][0]
            await room.handle_vote(pid, target)

        await asyncio.sleep(0.5)
        assert room.phase == PLAYING
        assert room.players[civilian_pid].is_eliminated is True
        # 出局玩家收到大厅消息
        eliminated_ws = dict(players)[civilian_pid]
        assert eliminated_ws.messages("lobby_update")
        # 未分胜负时全程不泄露身份
        all_msgs = [m for _, ws in players for m in ws.sent]
        assert all("role" not in m for m in all_msgs)

    asyncio.run(run())


def test_vote_tie_no_elimination():
    _patch_timers()

    async def run():
        room = GameRoom()
        players = await join_n(room, 4)
        await room.handle_start(players[0][0])

        ids = [p[0] for p in players]
        await room.handle_enter_voting(ids[0])
        await room.handle_vote(ids[0], ids[2])
        await room.handle_vote(ids[1], ids[2])
        await room.handle_vote(ids[2], ids[0])
        await room.handle_vote(ids[3], ids[0])

        await asyncio.sleep(0.5)
        assert room.phase == PLAYING
        assert all(not p.is_eliminated for p in room.players.values())
        # 平局提示已下发
        all_msgs = [m for _, ws in players for m in ws.sent]
        assert any(m["type"] == "vote_result" and m.get("result") == "tie" for m in all_msgs)
        # 平票不淘汰、不出现身份
        assert all("role" not in m for m in all_msgs)

    asyncio.run(run())


def test_vote_eliminate_undercover_civilian_wins():
    _patch_timers()

    async def run():
        room = GameRoom()
        players = await join_n(room, 4)
        await room.handle_start(players[0][0])

        undercover_pid = [pid for pid, p in room.players.items() if p.role == "undercover"][0]
        await room.handle_enter_voting(players[0][0])

        for pid, ws in players:
            target = undercover_pid if pid != undercover_pid else players[0][0]
            await room.handle_vote(pid, target)

        await asyncio.sleep(0.6)
        # 平民胜利 -> 展示词条 -> 回大厅并清除出局状态
        assert room.phase == LOBBY
        assert all(not p.is_eliminated for p in room.players.values())
        all_msgs = [m for _, ws in players for m in ws.sent]
        assert any(m["type"] == "game_over" and m["winner"] == "civilian" for m in all_msgs)
        assert any(m["type"] == "show_words" for m in all_msgs)
        # 只有获胜后才按序揭示：game_over -> show_words（双方词）-> 回大厅
        go_idx = next(i for i, m in enumerate(all_msgs) if m["type"] == "game_over")
        sw_idx = next(i for i, m in enumerate(all_msgs) if m["type"] == "show_words")
        assert go_idx < sw_idx
        assert any(m["type"] == "lobby_update" for m in all_msgs[sw_idx + 1:])
        show = all_msgs[sw_idx]
        assert show["civilian_word"] and show["undercover_word"]
        # 全程不泄露每个玩家的身份字段，回大厅后身份被清空
        assert all("role" not in m for m in all_msgs)
        assert all(p.role is None for p in room.players.values())

    asyncio.run(run())
