(function () {
  "use strict";

  var ws = null;
  var playerId = null;
  var myName = "";
  var myWord = null;
  var hasVoted = false;
  var joined = false;
  var rejected = false;
  var voteInterval = null;
  var reconnectTimer = null;
  var heartbeatInterval = null;

  var token = localStorage.getItem("wiu_token") || "";
  var storedName = localStorage.getItem("wiu_name") || "";

  var el = {
    login: document.getElementById("screen-login"),
    lobby: document.getElementById("screen-lobby"),
    game: document.getElementById("screen-game"),
    vote: document.getElementById("screen-vote"),
    nameInput: document.getElementById("name-input"),
    btnJoin: document.getElementById("btn-join"),
    loginError: document.getElementById("login-error"),
    lobbyStatus: document.getElementById("lobby-status"),
    outBanner: document.getElementById("out-banner"),
    playerList: document.getElementById("player-list"),
    btnStart: document.getElementById("btn-start"),
    lobbyError: document.getElementById("lobby-error"),
    myWord: document.getElementById("my-word"),
    btnEndRound: document.getElementById("btn-end-round"),
    btnEnterVote: document.getElementById("btn-enter-vote"),
    voteTimer: document.getElementById("vote-timer"),
    voteList: document.getElementById("vote-list"),
    btnAbstain: document.getElementById("btn-abstain"),
    voteDone: document.getElementById("vote-done"),
    overlay: document.getElementById("overlay"),
    overlayTitle: document.getElementById("overlay-title"),
    overlaySub: document.getElementById("overlay-sub")
  };

  function showScreen(id) {
    ["login", "lobby", "game", "vote"].forEach(function (k) {
      el[k].classList.toggle("active", k === id);
    });
  }

  function showOverlay(title, sub) {
    el.overlayTitle.textContent = title;
    el.overlaySub.textContent = sub || "";
    el.overlay.classList.remove("hidden");
  }

  function clearOverlay() {
    el.overlay.classList.add("hidden");
  }

  function setError(text) {
    el.loginError.textContent = text || "";
  }

  function send(obj) {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(obj));
    }
  }

  function wsUrl() {
    var proto = location.protocol === "https:" ? "wss" : "ws";
    return proto + "://" + location.host + "/ws";
  }

  function connect(joinInfo) {
    if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
      return;
    }
    ws = new WebSocket(wsUrl());

    ws.onopen = function () {
      if (joinInfo) {
        send({ type: "join", name: joinInfo.name, token: joinInfo.token });
      }
    };

    ws.onmessage = function (evt) {
      var msg;
      try {
        msg = JSON.parse(evt.data);
      } catch (e) {
        return;
      }
      handleMessage(msg);
    };

    ws.onclose = function () {
      if (voteInterval) {
        clearInterval(voteInterval);
        voteInterval = null;
      }
      stopHeartbeat();
      if (joined && !rejected) {
        scheduleReconnect();
      } else if (!joined) {
        showScreen("login");
      }
    };
  }

  function scheduleReconnect() {
    if (reconnectTimer) return;
    reconnectTimer = setTimeout(function () {
      reconnectTimer = null;
      connect({ name: myName || storedName, token: token });
    }, 1500);
  }

  function startHeartbeat() {
    stopHeartbeat();
    heartbeatInterval = setInterval(function () {
      send({ type: "ping" });
    }, 10000);
  }

  function stopHeartbeat() {
    if (heartbeatInterval) {
      clearInterval(heartbeatInterval);
      heartbeatInterval = null;
    }
  }

  function handleMessage(msg) {
    switch (msg.type) {
      case "joined":
        playerId = msg.player_id;
        myName = msg.name;
        joined = true;
        token = playerId;
        localStorage.setItem("wiu_token", token);
        localStorage.setItem("wiu_name", myName);
        startHeartbeat();
        break;

      case "lobby_update":
        renderLobby(msg);
        break;

      case "error":
        rejected = true;
        if (msg.code === "invalid_token") {
          localStorage.removeItem("wiu_token");
          localStorage.removeItem("wiu_name");
          token = "";
          storedName = "";
          myName = "";
          el.nameInput.value = "";
        }
        setError(msg.message || "出错了");
        showScreen("login");
        break;

      case "game_started":
        myWord = msg.word;
        el.myWord.textContent = myWord;
        clearOverlay();
        showScreen("game");
        break;

      case "vote_phase":
        hasVoted = !!msg.voted;
        renderVote(msg);
        break;

      case "vote_ack":
        hasVoted = true;
        renderVoteDone();
        break;

      case "vote_result":
        if (msg.result === "tie") {
          showOverlay("本轮平局", "");
        } else if (msg.result === "eliminated") {
          showOverlay(msg.eliminated_name + " 被淘汰", "");
        }
        break;

      case "round_continue":
        clearOverlay();
        showScreen("game");
        break;

      case "game_over":
        showOverlay(
          msg.winner === "civilian" ? "游戏结束，平民胜利" : "游戏结束，卧底胜利",
          msg.eliminated_name ? "本轮淘汰：" + msg.eliminated_name : ""
        );
        break;

      case "show_words":
        showOverlay("平民词：" + msg.civilian_word, "卧底词：" + msg.undercover_word);
        break;

      default:
        break;
    }
  }

  function renderLobby(msg) {
    clearOverlay();
    showScreen("lobby");

    var players = msg.players || [];
    var me = players.filter(function (p) { return p.id === playerId; })[0];
    var isOut = !!(me && me.eliminated);

    el.outBanner.classList.toggle("hidden", !isOut);
    el.btnStart.classList.toggle("hidden", isOut || !msg.can_start);

    var count = players.length;
    el.lobbyStatus.textContent = isOut
      ? "本轮已出局，等待下一局…"
      : "当前 " + count + " 人" + (count >= 4 ? "，可以开始游戏" : "，至少 4 人可开始");

    el.playerList.innerHTML = "";
    players.forEach(function (p) {
      var li = document.createElement("li");
      var nameSpan = document.createElement("span");
      nameSpan.className = "name";
      nameSpan.textContent = p.name + (p.id === playerId ? "（我）" : "");
      li.appendChild(nameSpan);

      var tag = document.createElement("span");
      if (p.eliminated) {
        tag.className = "tag";
        tag.textContent = "已出局";
      }
      li.appendChild(tag);
      el.playerList.appendChild(li);
    });
  }

  function renderVote(msg) {
    clearOverlay();
    showScreen("vote");
    hasVoted = !!msg.voted;

    var players = (msg.players || []).filter(function (p) { return p.id !== playerId; });
    el.voteList.innerHTML = "";

    players.forEach(function (p) {
      var li = document.createElement("li");
      var nameSpan = document.createElement("span");
      nameSpan.className = "name";
      nameSpan.textContent = p.name;
      li.appendChild(nameSpan);

      var btn = document.createElement("button");
      btn.className = "vote-btn";
      btn.textContent = "投票";
      btn.addEventListener("click", function () {
        if (hasVoted) return;
        send({ type: "vote", target_id: p.id });
      });
      li.appendChild(btn);
      el.voteList.appendChild(li);
    });

    if (hasVoted) {
      renderVoteDone();
    } else {
      el.voteDone.classList.add("hidden");
      el.btnAbstain.classList.remove("hidden");
      el.btnAbstain.disabled = false;
      startVoteTimer(msg.seconds);
    }
  }

  function renderVoteDone() {
    hasVoted = true;
    if (voteInterval) {
      clearInterval(voteInterval);
      voteInterval = null;
    }
    el.voteDone.classList.remove("hidden");
    el.btnAbstain.classList.add("hidden");
    var btns = el.voteList.querySelectorAll(".vote-btn");
    btns.forEach(function (b) { b.disabled = true; });
  }

  function startVoteTimer(seconds) {
    if (voteInterval) clearInterval(voteInterval);
    var deadline = Date.now() + (seconds || 0) * 1000;
    function tick() {
      var remain = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
      el.voteTimer.textContent = "剩余 " + remain + " 秒";
      if (remain <= 0) {
        clearInterval(voteInterval);
        voteInterval = null;
      }
    }
    tick();
    voteInterval = setInterval(tick, 200);
  }

  // 登录按钮
  el.btnJoin.addEventListener("click", function () {
    var name = el.nameInput.value.trim();
    if (!name) {
      setError("请输入游戏名字");
      return;
    }
    setError("");
    rejected = false;
    joined = false;
    myName = name;
    connect({ name: name, token: token });
  });

  el.nameInput.addEventListener("keydown", function (e) {
    if (e.key === "Enter") el.btnJoin.click();
  });

  // 大厅：开始游戏
  el.btnStart.addEventListener("click", function () {
    send({ type: "start_game" });
  });

  // 游戏：进入投票 / 结束本轮
  el.btnEnterVote.addEventListener("click", function () {
    send({ type: "enter_voting" });
  });

  el.btnEndRound.addEventListener("click", function () {
    send({ type: "end_round" });
  });

  // 投票：弃票
  el.btnAbstain.addEventListener("click", function () {
    if (hasVoted) return;
    send({ type: "vote", target_id: null });
  });

  // 初始化
  if (token && storedName) {
    // 自动重连
    myName = storedName;
    showScreen("login");
    setError("");
    el.nameInput.value = storedName;
    el.loginError.textContent = "正在重新连接…";
    connect({ name: storedName, token: token });
  } else {
    showScreen("login");
  }
})();
