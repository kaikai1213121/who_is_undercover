# 谁是卧底 —— 线上多人派对游戏

一个使用 **Python (FastAPI) + 原生网页前端** 实现的实时多人「谁是卧底」派对游戏。支持登录、大厅、词条分发、15 秒投票、出局管理与胜负结算，全程通过 WebSocket 实时同步。

> 系统不包含内建发言环节，发言由玩家通过语音电话或线下方式完成。

## 功能特性

- 登录输入游戏名进入大厅，大厅内人数实时同步
- 人数 ≥ 4 人时可开始游戏，游戏进行中新玩家无法进入
- 卧底数按人数自动确定：≤6 人 1 个、7~9 人 2 个、>9 人 3 个
- 词条只对对应玩家可见，本地 JSON 词库包含 4000+ 对多类别词对
- 投票环节每人 1 票、可弃票、15 秒倒计时、超时视为弃票
- 平票展示「本轮平局」且不淘汰；否则淘汰最高票玩家
- 胜负自动判定，结束后展示平民词/卧底词，随后回到大厅并清除出局状态
- 掉线玩家保留本轮座位不被踢出，掉线未投票视为弃票

## 游戏规则

### 登录与大厅

1. 玩家进入网站，先进入登录界面，输入**游戏名字**。
2. 点击「进入游戏」进入玩家大厅。
3. 大厅内玩家数量 **≥ 4 人**时出现「开始游戏」按钮，任意大厅内玩家都可点击。
4. 游戏开始后，新玩家无法进入，并提示「游戏已在进行」。

### 人数与卧底数量

- 人数 **< 4 人**时无法开始游戏。
- 人数 **≤ 6 人**：1 个卧底。
- 人数 **7 ~ 9 人**：2 个卧底。
- 人数 **> 9 人**：3 个卧底。

### 词条分发与游戏界面

1. 游戏开始后，游戏界面显示每位玩家对应的词条（只显示自己的词）。
2. 游戏界面提供两个按钮：
   - **「结束本轮游戏」**：终止本轮退回大厅，新玩家可加入，已加入玩家无需重新登录。
   - **「进入投票环节」**：所有玩家进入投票界面。

### 投票环节

1. 投票状态分为弃票与投票两种。
2. 每个玩家**仅可投票 1 次**。
3. 投票环节持续 **15 秒**。
4. 超时未投票的玩家视为弃票。
5. 判定规则：
   - 平票：全屏展示「本轮平局」3 秒，不淘汰任何玩家。
   - 否则：淘汰**被投票最多**的玩家。
6. 被淘汰的玩家退回大厅，显示「您已出局」，不能进行任何操作。

### 胜负判定

- 100% 的卧底被投票出局 → 「游戏结束，平民胜利」，全屏 3 秒。
- 卧底数 ≥ 平民数 → 「游戏结束，卧底胜利」，全屏 3 秒。

### 结束流程

1. 胜负提示展示完成后，展示**平民词与卧底词**，全屏 3 秒。
2. 随后回到大厅，清除所有出局状态，玩家可开启下一局。

### 掉线处理

- 游戏过程中玩家掉线，保留其本轮座位，不踢出。
- 投票环节掉线未操作，视为弃票。

### 词库

- 本地 `words.json` 包含 **4000+ 对**（平民词 + 卧底词），覆盖食物、饮品、职业、身份、动作、活动、场景、动物、物品、自然等 50+ 类别。

## 技术栈

- 后端：Python 3.10+、FastAPI、Uvicorn、WebSocket
- 前端：原生 HTML + CSS + JavaScript（WebSocket）
- 数据：内存状态 + 本地 JSON 词库（单房间、单机部署）

## 目录结构

```
.
├── main.py               # FastAPI 入口：静态资源 + WebSocket 路由
├── game_state.py         # 房间状态机、连接管理、投票/胜负逻辑
├── word_bank.py          # 词库加载、卧底数规则、角色分配
├── words.json            # 本地词库（4000+ 对）
├── generate_words.py     # 词库生成/校验脚本
├── static/               # 前端页面（index.html / style.css / app.js）
├── tests/                # 单元测试与集成测试
├── requirements.txt      # 运行时依赖
├── requirements-dev.txt  # 测试依赖
├── Dockerfile
└── docker-compose.yml
```

## 快速开始（本地运行）

环境要求：Python 3.10+。

```bash
# 1. 创建并激活虚拟环境（可选但推荐）
python3 -m venv .venv
source .venv/bin/activate

# 2. 安装依赖
pip install -r requirements.txt

# 3. 启动服务
uvicorn main:app --host 0.0.0.0 --port 8000
```

浏览器访问 http://localhost:8000 ，打开多个标签页/设备即可开始一局游戏。

> 说明：房间状态保存在后端进程内存中，请使用单 worker 部署（Uvicorn 默认即为单进程，不要使用 `--workers N`）。

## Docker 部署

```bash
# 方式一：docker-compose（推荐）
docker compose up -d --build

# 方式二：手动构建运行
docker build -t who-is-undercover .
docker run -d -p 8000:8000 who-is-undercover
```

访问 http://<服务器地址>:8000 。

### 静态资源缓存与版本号

- 首页 HTML 返回 `Cache-Control: no-cache`，浏览器每次都会向服务端校验，保证 HTML 始终最新。
- `/static/*` 静态资源返回 `Cache-Control: public, max-age=300, must-revalidate`，并保留 ETag / Last-Modified，未变化时走 304。
- `index.html` 中 `app.js` / `style.css` 的引用带 `?v=__BUILD_VERSION__`，Docker 构建时由 `Dockerfile` 的 `sed` 替换为当前 epoch 秒，实现发布即变版本号、客户端不命中旧缓存。

## 部署后的运维

> 以下命令均在项目目录（服务器上为你的实际路径）下执行。

### 项目停止后如何再启动

**Docker 方式**（推荐）：

```bash
docker compose up -d          # 代码有改动时用：docker compose up -d --build
```

**uvicorn 方式**：

```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

### 停止 / 查看状态 / 查看日志

**Docker**：

```bash
docker compose down          # 停止（删除容器，保留镜像）
docker compose ps            # 查看状态
docker compose logs -f app   # 查看日志（-f 持续跟踪，Ctrl+C 退出）
```

**uvicorn**：

```bash
pgrep -af "uvicorn main:app"   # 查看状态
pkill -f "uvicorn main:app"    # 停止
```

前台运行时日志直接打印在终端；使用 nohup 后台运行时见下文日志命令。

### 服务器重启后是否自动恢复

- **Docker**：`docker-compose.yml` 已配置 `restart: unless-stopped`，只要 Docker 服务开机自启（`systemctl enable docker`），服务器重启后容器会自动拉起，无需手动干预。
- **uvicorn / nohup**：不会自动恢复，服务器重启后进程消失，需手动重新启动；需要开机自启用下文的 systemd。

### 后台常驻与开机自启

**nohup（后台常驻，但不随开机自启）**：

```bash
nohup uvicorn main:app --host 0.0.0.0 --port 8000 > app.log 2>&1 &
tail -f app.log                 # 查看日志
pkill -f "uvicorn main:app"     # 停止
```

**systemd（推荐：开机自启 + 崩溃自恢复）**：

新建 `/etc/systemd/system/who-is-undercover.service`：

```ini
[Unit]
Description=Who Is Undercover
After=network.target

[Service]
WorkingDirectory=/path/to/Who_is_undercover
ExecStart=python3 -m uvicorn main:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

> 将 `WorkingDirectory` 改为项目实际路径；若使用虚拟环境，把 `ExecStart` 改为 `/path/to/Who_is_undercover/.venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000`。注意不要加 `--workers`（本项目为单进程内存状态）。

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now who-is-undercover   # 开机自启并立即启动
sudo systemctl status who-is-undercover          # 查看状态
sudo journalctl -u who-is-undercover -f          # 查看日志
sudo systemctl restart who-is-undercover         # 重启
sudo systemctl stop who-is-undercover            # 停止
```

## 运行测试

```bash
pip install -r requirements-dev.txt
pytest -q
```

测试覆盖：

- 词库校验（数量 ≥ 4000、去重、结构合法、类别覆盖）
- 卧底数规则（4/6/7/9/10 人边界）
- 投票统计（平票、最高票、全体弃票）
- 胜负判定（平民胜、卧底胜）
- 集成流程（登录→开始→投票→淘汰→结算→回大厅）

## WebSocket 消息协议（简要）

客户端 → 服务端：

| 类型 | 说明 |
| --- | --- |
| `join` | 进入大厅（携带 `name`、可选 `token` 用于重连） |
| `start_game` | 开始游戏 |
| `enter_voting` | 进入投票环节 |
| `vote` | 投票（`target_id` 为 `null` 表示弃票） |
| `end_round` | 结束本轮游戏 |

服务端 → 客户端：

| 类型 | 说明 |
| --- | --- |
| `joined` / `lobby_update` | 加入成功 / 大厅状态 |
| `error` | 错误（如「游戏已在进行」） |
| `game_started` | 下发自己的词条与身份 |
| `vote_phase` / `vote_ack` | 进入投票 / 投票确认 |
| `vote_result` | 投票结果（平局或淘汰） |
| `round_continue` | 回到游戏界面继续下一轮 |
| `game_over` / `show_words` | 胜负提示 / 展示平民词与卧底词 |
