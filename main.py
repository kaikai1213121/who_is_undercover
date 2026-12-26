# -*- coding: utf-8 -*-
"""FastAPI 应用入口：静态资源服务 + WebSocket 游戏连接。"""

import json
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

import game_state

HERE = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(HERE, "static")

STATIC_CACHE_CONTROL = "public, max-age=300, must-revalidate"


class CacheStaticFiles(StaticFiles):
    """给静态资源补缓存头，仍保留 ETag/Last-Modified 走 304 校验。"""

    def file_response(self, full_path, stat_result, scope, status_code=200):
        response = super().file_response(full_path, stat_result, scope, status_code)
        response.headers["Cache-Control"] = STATIC_CACHE_CONTROL
        return response


room = game_state.GameRoom()


@asynccontextmanager
async def lifespan(app):
    room.start_sweeper()
    yield
    await room.stop_sweeper()


app = FastAPI(title="谁是卧底", lifespan=lifespan)

app.mount("/static", CacheStaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
async def index():
    return FileResponse(
        os.path.join(STATIC_DIR, "index.html"),
        headers={"Cache-Control": "no-cache"},
    )


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    player_id = None
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except Exception:
                continue

            mtype = msg.get("type")
            if mtype == "join":
                player_id = await room.handle_join(websocket, msg.get("name"), msg.get("token"))
                if player_id is None:
                    break  # 被拒绝（如游戏已在进行 / 会话失效）
            elif mtype == "ping":
                await room.handle_ping(player_id)
            elif mtype == "start_game":
                await room.handle_start(player_id)
            elif mtype == "enter_voting":
                await room.handle_enter_voting(player_id)
            elif mtype == "end_round":
                await room.handle_end_round(player_id)
            elif mtype == "vote":
                await room.handle_vote(player_id, msg.get("target_id"))
    except WebSocketDisconnect:
        pass
    finally:
        if player_id:
            await room.handle_disconnect(player_id, websocket)
