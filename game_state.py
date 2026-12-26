# -*- coding: utf-8 -*-
"""房间状态机与 WebSocket 连接管理（单房间、单机部署）。"""

import asyncio
import json
import uuid
from dataclasses import dataclass
from typing import Optional

import word_bank

# 阶段常量
LOBBY = "lobby"
PLAYING = "playing"
VOTING = "voting"
ENDED = "ended"

VOTE_SECONDS = 15
OVERLAY_SECONDS = 3

# 心跳与掉线检测
HEARTBEAT_INTERVAL = 10.0   # 前端 ping 间隔（秒）
SWEEP_INTERVAL = 5.0        # 后台扫描间隔（秒）
STALE_AFTER = 15.0          # 超过该时长未收到 ping 判定离线（秒）


@dataclass
class Player:
    id: str
    name: str
    role: Optional[str] = None  # "civilian" / "undercover"
    word: Optional[str] = None
    is_eliminated: bool = False
    connected: bool = True
    last_seen: float = 0.0

    def to_public(self):
        return {"id": self.id, "name": self.name, "eliminated": self.is_eliminated}


def tally_votes(votes):
    """统计投票。votes: {player_id: target_id 或 None}。

    返回 (最高票数, 得票最高的玩家 id 列表)。弃票不计入任何目标。
    """
    counts = {}
    for target in votes.values():
        if target:
            counts[target] = counts.get(target, 0) + 1
    if not counts:
        return 0, []
    max_count = max(counts.values())
    top = [pid for pid, c in counts.items() if c == max_count]
    return max_count, top


def check_win(players):
    """判定胜负。players: list[Player]。

    返回 "civilian" / "undercover" / None（未分胜负）。
    """
    alive = [p for p in players if not p.is_eliminated]
    undercovers = [p for p in alive if p.role == "undercover"]
    civilians = [p for p in alive if p.role == "civilian"]
    if not undercovers:
        return "civilian"
    if len(undercovers) >= len(civilians):
        return "undercover"
    return None


class GameRoom:
    def __init__(self, words_path=None):
        self.players = {}            # id -> Player
        self.connections = {}        # id -> WebSocket
        self.phase = LOBBY
        self.category = None
        self.civilian_word = None
        self.undercover_word = None
        self.votes = {}              # player_id -> target_id | None
        self.vote_deadline = 0.0
        self.words = word_bank.load_words(words_path) if words_path else word_bank.load_words()
        self._epoch = 0
        self._last_winner = None
        self._lock = asyncio.Lock()
        self._sweeper_task = None

    # ------------------------------------------------------------------ 工具
    def _can_start(self):
        return self.phase == LOBBY and len(self.players) >= 4

    def _lobby_update_message(self):
        return {
            "type": "lobby_update",
            "players": [p.to_public() for p in self.players.values()],
            "can_start": self._can_start(),
            "phase": LOBBY,
        }

    def _vote_phase_message(self, pid=None):
        loop = asyncio.get_running_loop()
        remaining = max(0, round(self.vote_deadline - loop.time(), 1))
        msg = {
            "type": "vote_phase",
            "seconds": remaining,
            "players": [p.to_public() for p in self.players.values() if not p.is_eliminated],
        }
        if pid is not None:
            msg["voted"] = pid in self.votes
        return msg

    def _tally_map(self):
        counts = {}
        for target in self.votes.values():
            if target:
                counts[target] = counts.get(target, 0) + 1
        return counts

    async def _send(self, pid, msg):
        ws = self.connections.get(pid)
        if ws is None:
            return
        try:
            await ws.send_text(json.dumps(msg, ensure_ascii=False))
        except Exception:
            pass

    async def _send_ws(self, ws, msg):
        try:
            await ws.send_text(json.dumps(msg, ensure_ascii=False))
        except Exception:
            pass

    async def _broadcast(self, msg):
        for pid in list(self.connections.keys()):
            await self._send(pid, msg)

    async def _broadcast_alive(self, msg):
        for pid in list(self.connections.keys()):
            p = self.players.get(pid)
            if p and not p.is_eliminated:
                await self._send(pid, msg)

    # ------------------------------------------------------------------ 连接
    async def handle_join(self, ws, name, token):
        """返回 player_id；若被拒绝则返回 None（调用方应关闭连接）。"""
        async with self._lock:
            now = asyncio.get_running_loop().time()

            # 重连：token 命中既有玩家
            if token and token in self.players:
                player = self.players[token]
                player.connected = True
                player.last_seen = now
                self.connections[token] = ws
                await self._send(token, {"type": "joined", "player_id": token, "name": player.name})
                await self._send_state(token)
                return token

            # token 未命中：已失效，让前端清除本地会话重新输入昵称
            if token:
                await self._send_ws(ws, {"type": "error", "code": "invalid_token", "message": "会话已失效，请重新输入昵称"})
                return None

            # 新玩家：仅在大厅阶段允许进入
            if self.phase != LOBBY:
                await self._send_ws(ws, {"type": "error", "message": "游戏已在进行"})
                return None

            name = (name or "").strip()
            if not name:
                await self._send_ws(ws, {"type": "error", "message": "请输入游戏名字"})
                return None

            pid = uuid.uuid4().hex
            self.players[pid] = Player(id=pid, name=name, last_seen=now)
            self.connections[pid] = ws
            await self._send(pid, {"type": "joined", "player_id": pid, "name": name})
            await self._broadcast(self._lobby_update_message())
            return pid

    async def handle_disconnect(self, pid, ws=None):
        async with self._lock:
            # 旧连接的迟到断开：忽略，避免误删已重连的新连接
            if ws is not None and self.connections.get(pid) is not ws:
                return
            player = self.players.get(pid)
            if player is None:
                return
            self.connections.pop(pid, None)
            if self.phase == LOBBY:
                # 大厅中掉线直接移除
                self.players.pop(pid, None)
                await self._broadcast(self._lobby_update_message())
            else:
                # 游戏中掉线：保留座位，不踢出
                player.connected = False

    async def _send_state(self, pid):
        player = self.players.get(pid)
        if player is None:
            return
        if self.phase == LOBBY or player.is_eliminated:
            await self._send(pid, self._lobby_update_message())
        elif self.phase == PLAYING:
            await self._send(pid, {"type": "game_started", "word": player.word})
        elif self.phase == VOTING:
            await self._send(pid, self._vote_phase_message(pid))
        elif self.phase == ENDED:
            await self._send(pid, {"type": "game_over", "winner": self._last_winner})

    # -------------------------------------------------------------- 掉线检测
    def _offline_pids_locked(self):
        now = asyncio.get_running_loop().time()
        return [
            pid for pid, p in self.players.items()
            if not p.connected or (now - p.last_seen) > STALE_AFTER
        ]

    def _purge_offline_locked(self):
        """回大厅时移除所有已离线（断连或心跳超时）的玩家。"""
        for pid in self._offline_pids_locked():
            self.players.pop(pid, None)
            self.connections.pop(pid, None)

    def _mark_stale_offline_locked(self):
        """执行一次离线扫描：大厅中移除离线玩家，对局中仅标记掉线保留座位。"""
        lobby_removed = False
        for pid in self._offline_pids_locked():
            player = self.players.get(pid)
            if player is None:
                continue
            self.connections.pop(pid, None)
            if self.phase == LOBBY:
                self.players.pop(pid, None)
                lobby_removed = True
            else:
                player.connected = False
        return lobby_removed

    async def handle_ping(self, pid):
        async with self._lock:
            player = self.players.get(pid)
            if player is None:
                return
            player.last_seen = asyncio.get_running_loop().time()
            await self._send(pid, {"type": "pong"})

    async def sweep_once(self):
        async with self._lock:
            lobby_removed = self._mark_stale_offline_locked()
            if lobby_removed:
                await self._broadcast(self._lobby_update_message())

    def start_sweeper(self):
        if self._sweeper_task is None or self._sweeper_task.done():
            self._sweeper_task = asyncio.create_task(self._sweeper_loop())

    async def stop_sweeper(self):
        task = self._sweeper_task
        if task is None:
            return
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        self._sweeper_task = None

    async def _sweeper_loop(self):
        while True:
            await asyncio.sleep(SWEEP_INTERVAL)
            await self.sweep_once()

    # ------------------------------------------------------------------ 开始
    async def handle_start(self, player_id):
        async with self._lock:
            if self.phase != LOBBY:
                return
            player = self.players.get(player_id)
            if player is None or player.is_eliminated:
                return
            if len(self.players) < 4:
                await self._send(player_id, {"type": "error", "message": "至少需要 4 人才能开始"})
                return

            undercover_num = word_bank.undercover_count(len(self.players))
            category, civilian, undercover = word_bank.pick_pair(self.words)
            undercover_ids = word_bank.assign_roles(list(self.players.keys()), undercover_num)

            self.category = category
            self.civilian_word = civilian
            self.undercover_word = undercover
            for pid, p in self.players.items():
                p.is_eliminated = False
                p.role = "undercover" if pid in undercover_ids else "civilian"
                p.word = undercover if p.role == "undercover" else civilian

            self.phase = PLAYING
            self.votes = {}
            self._epoch += 1

            # 各自下发自己的词条
            for pid, p in self.players.items():
                await self._send(pid, {"type": "game_started", "word": p.word})

    # ------------------------------------------------------------------ 结束本轮
    async def handle_end_round(self, player_id):
        async with self._lock:
            if self.phase not in (PLAYING, VOTING):
                return
            player = self.players.get(player_id)
            if player is None or player.is_eliminated:
                return
            await self._reset_to_lobby_locked()

    # ------------------------------------------------------------------ 投票
    async def handle_enter_voting(self, player_id):
        async with self._lock:
            if self.phase != PLAYING:
                return
            player = self.players.get(player_id)
            if player is None or player.is_eliminated:
                return

            self.phase = VOTING
            self.votes = {}
            self._epoch += 1
            epoch = self._epoch
            loop = asyncio.get_running_loop()
            self.vote_deadline = loop.time() + VOTE_SECONDS

            await self._broadcast_alive(self._vote_phase_message())
            asyncio.create_task(self._resolve_after_delay(epoch, VOTE_SECONDS))

    async def handle_vote(self, player_id, target_id):
        async with self._lock:
            if self.phase != VOTING:
                return
            player = self.players.get(player_id)
            if player is None or player.is_eliminated:
                return
            if player_id in self.votes:
                return  # 每人仅 1 票

            target = self.players.get(target_id) if target_id else None
            if target and target_id != player_id and not target.is_eliminated:
                self.votes[player_id] = target_id
            else:
                self.votes[player_id] = None  # 弃票

            await self._send(player_id, {"type": "vote_ack"})

    async def _resolve_after_delay(self, epoch, seconds):
        await asyncio.sleep(seconds)
        async with self._lock:
            if self._epoch != epoch or self.phase != VOTING:
                return
            await self._resolve_votes_locked()

    async def _resolve_votes_locked(self):
        max_count, top = tally_votes(self.votes)
        tally = self._tally_map()
        self._epoch += 1
        epoch = self._epoch

        if len(top) != 1:
            # 平票（含全体弃票）：不淘汰任何人
            self.phase = PLAYING
            asyncio.create_task(self._tie_flow(epoch, tally))
            return

        eliminated_id = top[0]
        player = self.players[eliminated_id]
        player.is_eliminated = True
        winner = check_win(list(self.players.values()))

        if winner:
            self.phase = ENDED
            self._last_winner = winner
            asyncio.create_task(self._win_flow(epoch, winner, eliminated_id, player.name))
        else:
            self.phase = PLAYING
            asyncio.create_task(self._eliminate_flow(epoch, eliminated_id, player.name, tally))

    async def _tie_flow(self, epoch, tally):
        async with self._lock:
            if self._epoch != epoch:
                return
            await self._broadcast_alive({"type": "vote_result", "result": "tie", "tally": tally})
        await asyncio.sleep(OVERLAY_SECONDS)
        async with self._lock:
            if self._epoch != epoch:
                return
            await self._broadcast_alive({"type": "round_continue"})

    async def _eliminate_flow(self, epoch, eliminated_id, name, tally):
        async with self._lock:
            if self._epoch != epoch:
                return
            await self._broadcast_alive({
                "type": "vote_result",
                "result": "eliminated",
                "eliminated_id": eliminated_id,
                "eliminated_name": name,
                "tally": tally,
            })
            await self._send(eliminated_id, self._lobby_update_message())
        await asyncio.sleep(OVERLAY_SECONDS)
        async with self._lock:
            if self._epoch != epoch:
                return
            await self._broadcast_alive({"type": "round_continue"})

    async def _win_flow(self, epoch, winner, eliminated_id, name):
        async with self._lock:
            if self._epoch != epoch:
                return
            await self._broadcast({
                "type": "game_over",
                "winner": winner,
                "eliminated_name": name,
            })
        await asyncio.sleep(OVERLAY_SECONDS)
        async with self._lock:
            if self._epoch != epoch:
                return
            await self._broadcast({
                "type": "show_words",
                "civilian_word": self.civilian_word,
                "undercover_word": self.undercover_word,
            })
        await asyncio.sleep(OVERLAY_SECONDS)
        async with self._lock:
            if self._epoch != epoch:
                return
            await self._reset_to_lobby_locked()

    async def _reset_to_lobby_locked(self):
        self.phase = LOBBY
        self.category = None
        self.civilian_word = None
        self.undercover_word = None
        self.votes = {}
        self._epoch += 1

        for p in self.players.values():
            p.role = None
            p.word = None
            p.is_eliminated = False

        # 大厅中清理已掉线的玩家（含心跳超时）
        self._purge_offline_locked()

        await self._broadcast(self._lobby_update_message())
