/* Host page: the host's phone. Sends the same commands as the keyboard and show page; the server keeps the state.
   URL options for headless checks: ?test=1&once=1, &click=<css selector> (tap one button once). */
"use strict";

(() => {
  const P = GSB.params, esc = GSB.esc, TEST = P.get("test") === "1";
  const app = document.getElementById("app");
  let S = null, recvAt = 0, linkState = true, quizzes = null, savedGame = false, showPicker = false;
  let editing = null;            // {pid, name, score} while a player row is being edited
  let armed = null, armedTimer = 0, toastMsg = "", toastTimer = 0, clicked = 0, buzzersOpen = true, triedPw = false;
  let sys = null, sysTimer = 0;  // /api/system: version + update status
  let aiInfo = null;              // /api/ai: has_key, hint, model (never the key itself)
  let aiKeyDraft = "", aiModelDraft = null;   // typed but not saved yet (the page redraws on every state change)

  // ---------------------------------------------------------------- helpers
  const byId = () => Object.fromEntries(((S && S.players) || []).map(p => [p.id, p]));
  const fmt = n => Number(n).toLocaleString("en").replace(/,/g, " ");
  const btn = (act, label, cls, data) =>
    `<button class="btn ${cls || ""}" data-act="${act}" ${Object.entries(data || {}).map(([k, v]) => `data-${k}="${esc(v)}"`).join(" ")}>${label}</button>`;
  const cmdBtn = (cmd, label, cls, args) => btn("cmd", label, cls, { cmd, args: JSON.stringify(args || {}) });
  // dangerous actions need a second tap within 3 s
  const confirmBtn = (key, cmd, label, cls, args) => armed === key
    ? btn("cmd", "Tap again to confirm", "confirm " + (cls || ""), { cmd, args: JSON.stringify(args || {}), key })
    : btn("arm", label, cls, { key });

  function toast(msg) {
    toastMsg = String(msg);
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toastMsg = ""; render(); }, 3500);
    render();
  }

  function send(cmd, args) {
    if (navigator.vibrate && !TEST) navigator.vibrate(25);
    return GSB.cmd(cmd, args).catch(toast);
  }

  function signal(rssi) {
    const n = rssi == null ? 0 : rssi > -60 ? 3 : rssi > -75 ? 2 : 1;
    return `<span class="sig">${[1, 2, 3].map(i => `<i class="${i <= n ? "on" : ""}"></i>`).join("")}</span>`;
  }

  function battery(b) {
    if (!b || b.battery == null) return "";
    return `<span class="bat ${b.battery < 20 ? "low" : ""}">${b.battery}%</span>`;
  }

  // ---------------------------------------------------------------- views
  function header() {
    const r = (S && S.radio) || {};
    const ps = (S && S.players) || [];
    const lost = ps.filter(p => !p.connected).length;
    const q = S && S.quiz;
    let pos = "";
    if (q && q.round_index != null) pos = ` &middot; R${q.round_index + 1} Q${q.question_index + 1}/${q.rounds[q.round_index].questions}`;
    const dot = !r.connected ? "bad" : lost ? "warn" : "";
    let h = `<div class="hdr"><span class="brand">HOST</span><span class="info"><i class="dot ${dot}"></i>${r.connected ? "Radio OK" : "No radio"} &middot; ${ps.length - lost}/${ps.length}${pos}</span></div>`;
    if (linkState !== true) h += '<div class="banner bad">Connection to the hub lost &mdash; reconnecting&hellip;</div>';
    else if (!r.connected) h += '<div class="banner bad">Radio lost &mdash; buzzers can\'t answer. Judge by voice.</div>';
    if (S && S.paused) h += '<div class="banner pause">Paused &mdash; timers stopped</div>';
    return h;
  }

  function loginView(err) {
    return `<main><div class="login"><h1>GETTIC'S <b>GAME SHOW</b></h1><div class="sub" style="text-align:center">Host login. The password is on the hub's small screen.</div>
      <input id="pw" type="password" autocomplete="current-password" placeholder="Password" autofocus>
      ${btn("login", "Log in", "primary big")}<div class="err">${esc(err || "")}</div></div></main>`;
  }

  function pickerView() {
    let h = '<main><h2>Choose a quiz</h2>';
    if (savedGame) h += `<div class="card"><div class="lbl">Saved game</div><div class="sub" style="margin:4px 0 10px">A game was running when the hub stopped. Continue with the same players and scores.</div>${cmdBtn("resume_game", "Resume saved game", "primary big")}</div>`;
    if (!quizzes) h += '<div class="sub">Loading&hellip;</div>';
    else if (!quizzes.length) h += '<div class="card sub">No quizzes on the hub yet. Make one in the editor or copy one in with a USB stick.</div>';
    else h += '<div class="list">' + quizzes.map(q => `<div class="quiz"><span class="t">${esc(q.title)}<small>${q.ok ? q.questions + " questions" : "Problem: " + esc(q.error)}</small></span>
      ${q.ok ? `<button class="sbtn" style="min-width:90px" data-act="cmd" data-cmd="load_quiz" data-args='${esc(JSON.stringify({ quiz_id: q.id }))}'>Load</button>` : ""}</div>`).join("") + "</div>";
    if (S && S.quiz) h += btn("closepicker", "Back to the game", "ghost");
    h += '<a class="btn ghost" id="open-editor" href="/editor/" target="_blank" rel="noopener" style="margin-top:10px">Open quiz editor</a>';
    return h + boxSection() + aiSection() + "</main>";
  }

  // optional: an Anthropic API key for "Make it automatically" in the quiz editor. The page never gets the key
  // back, only a hint like "sk-ant-...a1B2".
  function aiSection() {
    if (!aiInfo) return "";
    let h = '<h2>AI quiz maker <span class="hint">optional</span></h2><div class="card">';
    if (aiInfo.has_key) {
      h += `<div class="lbl">Anthropic API key</div><div class="keyrow"><code id="ai-hint">${esc(aiInfo.hint)}</code><span class="badge ok">SAVED</span></div>
        <div class="sub" style="margin-bottom:10px">Kept only on this hub, never in quiz files, and sent only to Anthropic. Used by "Make it with AI" in the quiz editor; billed to that Anthropic account.</div>
        <label class="field" style="margin-bottom:10px"><span>AI model</span><input id="ai-model" value="${esc(aiModelDraft != null ? aiModelDraft : aiInfo.model)}" autocapitalize="off" autocomplete="off" spellcheck="false"><small>Leave as is unless you need another. Standard: ${esc(aiInfo.default_model)}</small></label>
        <div class="row2">${btn("aimodel", "Save model", "")}${armed === "aidel" ? btn("aidel", "Tap again to remove", "confirm") : btn("arm", "Remove the key", "ghost", { key: "aidel" })}</div>`;
    } else {
      h += `<div class="lbl">Anthropic API key</div><div class="sub" style="margin:4px 0 10px">Optional. With a key, the quiz editor makes a quiz draft in one step (needs a LAN cable with internet in the hub). Without one, "Make it with AI" works by copy and paste.</div>
        <label class="field" style="margin-bottom:10px"><span>Paste your key</span><input id="ai-key" type="password" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="sk-ant-..." value="${esc(aiKeyDraft)}"><small>From console.anthropic.com, API keys. Billed to your Anthropic account.</small></label>
        ${btn("aikey", "Save the key", "primary big")}`;
    }
    return h + "</div>";
  }

  function refreshAi() {
    return GSB.getJSON("/api/ai").then(r => { aiInfo = r; render(); }).catch(() => {});
  }
  function aiPost(path, body, msg) {
    return GSB.postJSON(path, body).then(r => { aiInfo = r; render(); toast(msg); }).catch(toast);
  }

  // the hub: version and the software update (between shows; needs a LAN cable with internet)
  function boxSection() {
    if (!sys) return "";
    const u = sys.update || {};
    const color = u.state === "failed" ? "#ff5a6a" : u.state === "done" ? "var(--ok-lt)" : "var(--warn)";
    let h = `<h2>Hub</h2><div class="card"><div class="lbl">Software version</div><div style="font-size:1.3em;font-weight:700;margin:2px 0 8px">${esc(sys.label || sys.version)}</div>`;
    if (u.state) h += `<div class="sub" id="upd-status" style="color:${color};margin-bottom:10px">${esc(u.msg || u.state)}</div>`;
    if (!sys.on_box) h += '<div class="sub">Updates work on the hub itself.</div>';
    else if (sys.busy) h += '<div class="sub">Updating&hellip; the show restarts by itself. Don\'t switch the hub off.</div>';
    else {
      h += '<div class="sub" style="margin-bottom:10px">Gets the newest version from the internet (plug a LAN cable with internet into the hub). Quizzes stay. A USB stick with an update file works too.</div>';
      h += armed === "update" ? btn("update", "Tap again to update", "confirm big") : btn("arm", "Check for updates", "big", { key: "update" });
    }
    h += "</div>";
    // switch off / restart: only on the hub itself (on a PC test run there is nothing to switch off)
    if (sys.on_box) {
      h += '<div class="card" id="power-card"><div class="lbl">Switch off</div>';
      if (sys.power === "poweroff") h += '<div class="sub" id="power-msg" style="color:var(--warn)">Switching off&hellip; Wait about 20 seconds, until the show screen is black and the green light on the hub has stopped blinking. Then unplug it.</div>';
      else if (sys.power === "reboot") h += '<div class="sub" id="power-msg" style="color:var(--warn)">Restarting&hellip; the show is back in about a minute. Reload this page then.</div>';
      else if (sys.busy) h += '<div class="sub">Not while the update is running.</div>';
      else {
        h += '<div class="sub" style="margin-bottom:10px">Switch the hub off here before you unplug it. Quizzes and the game are saved.</div><div class="row2">';
        h += armed === "poweroff" ? btn("power", "Tap again to switch off", "confirm", { action: "poweroff" }) : btn("arm", "Switch off", "", { key: "poweroff" });
        h += armed === "reboot" ? btn("power", "Tap again to restart", "confirm", { action: "reboot" }) : btn("arm", "Restart", "ghost", { key: "reboot" });
        h += "</div>";
      }
      h += "</div>";
    }
    return h;
  }

  function refreshSystem() {
    return GSB.getJSON("/api/system").then(r => {
      sys = r; render();
      clearTimeout(sysTimer);
      if (r.busy) sysTimer = setTimeout(refreshSystem, 2000);
    }).catch(() => {});
  }

  function playerRow(p, opts) {
    const b = (S.buzzers || []).find(x => x.id === p.id);
    const cls = ["prow"];
    if (!p.connected) cls.push("lost");
    if (opts.lobby && !p.named) cls.push("new");
    if (editing && editing.pid === p.id) {
      // open editor: name, and in a game big -100 / +100 buttons and an exact score
      return `<div class="pedit" style="--pc:${esc(p.color)}"><div class="lbl">Player ${p.slot} &middot; ${esc(p.color_name)}</div>
        <input id="edit-name" value="${esc(editing.name)}" maxlength="20" placeholder="Type the name" enterkeyhint="done">
        ${opts.lobby ? "" : `<div class="row3"><button class="btn bad" data-act="adj" data-p="${p.id}" data-d="-100">&minus;100</button>
          <input id="edit-score" type="number" inputmode="numeric" value="${esc(editing.score)}">
          <button class="btn ok" data-act="adj" data-p="${p.id}" data-d="100">+100</button></div>`}
        <div class="row2"><button class="btn primary" data-act="save">Save</button><button class="btn ghost" data-act="cancel">Close</button></div></div>`;
    }
    const badges = (!p.named && opts.lobby ? '<span class="badge">NEW</span>' : "") + (!p.connected ? '<span class="badge lost">NO SIGNAL</span>' : "") +
      (opts.out && opts.out.has(p.id) ? '<span class="badge out">OUT</span>' : "");
    const sub = `${badges}P${p.slot} ${battery(b)}${b && p.connected && S.radio.connected ? signal(b.rssi) : ""}`;
    const right = opts.lobby ? `<button class="sbtn" data-act="edit" data-p="${p.id}">${p.named ? "Rename" : "Name"}</button>`
      : `<span class="sc">${fmt(p.score)}</span>`;
    const extra = opts.pick ? opts.pick(p) : "";
    const tap = opts.lobby ? "" : ` data-act="edit" data-p="${p.id}"`;   // in a game: tap the row to change score or name
    return `<div class="${cls.join(" ")}" style="--pc:${esc(p.color)}"${tap}><span class="sw"></span><span class="nm">${esc(p.name)}<small>${sub}</small></span>${extra}${right}</div>`;
  }

  function lobbyView() {
    const ps = S.players || [];
    let h = `<main><div class="card"><div class="lbl">Quiz</div><div class="q">${esc(S.quiz.title)}</div>
      <div class="sub" style="margin-top:4px">${S.quiz.rounds.reduce((a, r) => a + r.questions, 0)} questions in ${S.quiz.rounds.length} rounds</div>
      <div style="margin-top:10px">${btn("openpicker", "Change quiz", "ghost")}</div></div>`;
    h += `<div class="card"><div class="lbl">Joining</div><div class="sub" style="margin-top:4px">${S.join_mode === "fixed_numbers"
      ? "Fixed numbers: every paired buzzer is a player." : "Players press their buzzer to join. Type each name as they appear."}
      ${S.pairing_open ? "<br>Pairing is on: press each new buzzer to add it." : ""}</div></div>`;
    if ((S.join_waiting || []).length) h += S.join_waiting.map(id => `<div class="card" style="display:flex;align-items:center;gap:10px"><span style="flex:1">Buzzer ${id} pressed and wants to join</span>${cmdBtn("add_player", "Add", "ok", { player: id }).replace('class="btn', 'style="width:auto;padding:0 18px" class="btn')}</div>`).join("");
    h += `<h2>Players (${ps.length})</h2><div class="list">${ps.map(p => playerRow(p, { lobby: true })).join("") || '<div class="sub card">Nobody yet. Ask the players to press their buzzers.</div>'}</div>`;
    return h + buzzersSection() + "</main>";
  }

  function questionCard() {
    const q = S.question;
    let opts = "";
    if (q.type === "choice") opts = '<div class="opts">' + (q.options || []).map((o, i) => {
      const k = "ABCD"[i];
      const n = S.mode && S.mode.split ? `<span class="n">${S.mode.split[k] || 0}</span>` : "";
      return `<div class="opt ${k === q.correct ? "right" : ""}"><span class="k">${k}</span>${esc(o)}${n}</div>`;
    }).join("") + "</div>";
    let ans = "";
    if (q.type === "buzz" && q.answer) ans = `<div class="answer">Answer: ${esc(q.answer)}</div>`;
    if (q.type === "truefalse") ans = `<div class="answer">Answer: ${q.correct ? "TRUE" : "FALSE"}</div>`;
    const pic = q.picture && S.quiz ? `<img class="qpic" alt="" src="/media/${encodeURIComponent(S.quiz.id)}/${q.picture.split("/").map(encodeURIComponent).join("/")}">` : "";
    const kind = { buzz: "Buzz-in", choice: "Multiple choice", truefalse: "True / false" }[q.type];
    return `<div class="card"><div class="lbl">${esc(S.quiz.round_title)} &middot; ${kind} &middot; ${q.points != null ? esc(q.points) + " pts" : ""}</div>
      <div class="q">${esc(q.text)}</div>${pic}${opts}${ans}${q.notes ? `<div class="notes">Note: ${esc(q.notes)}</div>` : ""}
      ${q.sound ? `<div style="margin-top:10px">${cmdBtn("play_sound", "&#9835; Play the sound again", "")}</div>` : ""}</div>`;
  }

  function buzzView() {
    const m = S.mode, pl = byId(), out = new Set(m.locked_out || []);
    let h = "<main>" + questionCard();
    if (m.state === "buzzed" && pl[m.winner]) {
      const w = pl[m.winner];
      const q = (m.queue || []).slice(0, 3).filter(x => pl[x.player]).map(x => x.late
        ? `<b>${esc(pl[x.player].name)}</b> <span class="late">pressed first (${(x.earlier_ms / 1000).toFixed(2)} s), signal came late</span>`
        : `<b>${esc(pl[x.player].name)}</b> +${(x.gap_ms / 1000).toFixed(2)} s`);
      h += `<div class="buzz" style="--pc:${esc(w.color)}"><span class="nm">${esc(w.name)}</span><span class="t">${m.countdown_ms != null ? '<span data-ms="countdown_ms"></span>s' : m.time_up ? "TIME" : ""}</span></div>`;
      if (q.length) h += `<div class="queue">Next in line: ${q.join(" &middot; ")}</div>`;
      h += `<div class="row2">${cmdBtn("judge_right", "&#10003; Right", "ok huge")}${cmdBtn("judge_wrong", "&#10007; Wrong", "bad huge")}</div>`;
      h += `<div class="row2">${cmdBtn("reveal", "Reveal answer", "")}${confirmBtn("skip", "skip", "Skip question", "ghost")}</div>`;
    } else if (m.state === "waiting") {
      h += cmdBtn("open_buzzers", "Open the buzzers", "primary huge");
      h += `<div class="row2">${cmdBtn("reveal", "Reveal answer", "")}${confirmBtn("skip", "skip", "Skip question", "ghost")}</div>`;
    } else {
      h += `<div class="waiting">Buzzers open<small>${m.time_left_ms != null ? 'Time left <span data-ms="time_left_ms"></span> s &middot; ' : ""}waiting for the first buzz&hellip;</small></div>`;
      h += `<div class="row2">${cmdBtn("reveal", "Reveal answer", "big")}${confirmBtn("skip", "skip", "Skip question", "ghost big")}</div>`;
    }
    if (m.attempts && m.attempts.length) h += `<div class="sub">Tried: ${m.attempts.map(a => `${esc((pl[a.player] || {}).name || "?")} ${a.right ? "&#10003;" : "&#10007;"}`).join(", ")}</div>`;
    h += `<h2>Players <span class="hint">tap to change points</span></h2><div class="list">${(S.players || []).map(p => playerRow(p, { out })).join("")}</div>`;
    return h + buzzersSection() + "</main>";
  }

  function choiceView() {
    const m = S.mode;
    const picks = m.picks || {};
    let h = "<main>" + questionCard();
    h += `<div class="card stat"><div><div class="big-num">${m.answered_count}/${m.players_total}</div><div class="sub">answered</div></div>
      <div><div class="big-num">${m.state === "open" ? '<span data-ms="time_left_ms"></span>' : "0"}</div><div class="sub">${m.state === "open" ? "seconds left" : "time is up"}</div></div></div>`;
    h += cmdBtn("reveal", m.state === "open" ? "End &amp; reveal now" : "Reveal the answer", "primary huge");
    h += confirmBtn("skip", "skip", "Skip question (no points)", "ghost");
    const pick = p => { const k = picks[p.id]; return `<span class="pick ${k || "none"}">${k || "&ndash;"}</span>`; };
    h += `<h2>Answers</h2><div class="list">${(S.players || []).map(p => playerRow(p, { pick })).join("")}</div>`;
    return h + buzzersSection() + "</main>";
  }

  function revealView() {
    const m = S.mode, pl = byId();
    let h = "<main>" + questionCard();
    if (m.type === "buzz") {
      const r = (m.attempts || []).find(a => a.right);
      h += `<div class="card"><div class="lbl">Result</div><div class="q">${m.skipped ? "Skipped" : r && pl[r.player] ? `${esc(pl[r.player].name)} <span class="pts">+${esc(S.question.points)}</span>` : "Nobody got it"}</div></div>`;
      h += `<h2>Players <span class="hint">tap to change points</span></h2><div class="list">${(S.players || []).map(p => playerRow(p, {})).join("")}</div>`;
    } else {
      const res = m.results || {};
      const pick = p => {
        const x = res[p.id];
        if (!x) return '<span class="pick none">&ndash;</span>';
        return `<span class="pick ${x.btn}">${x.btn}</span><span class="pts ${x.points < 0 ? "neg" : ""}" style="min-width:48px;text-align:right">${x.points > 0 ? "+" : ""}${x.points || ""}</span>`;
      };
      h += `<h2>Results</h2><div class="list">${(S.players || []).map(p => playerRow(p, { pick })).join("")}</div>`;
    }
    return h + buzzersSection() + "</main>";
  }

  function scoresView(final) {
    const pl = byId();
    let h = `<main><h2>${final ? "Final scores" : "Scoreboard on screen"}</h2><div class="list">${(S.ranking || []).map(id => playerRow(pl[id], {})).join("")}</div>`;
    if (final) h += `<div class="row2">${cmdBtn("lobby", "Back to lobby", "")}${btn("openpicker", "Another quiz", "ghost")}</div>`;
    return h + buzzersSection() + "</main>";
  }

  function buzzersSection() {
    const bs = S.buzzers || [], pl = byId();
    const rows = bs.map(b => {
      const p = pl[b.id];
      return `<div class="prow ${b.connected ? "" : "lost"}" style="--pc:${esc(p ? p.color : "#555")}"><span class="sw"></span>
        <span class="nm">${p ? esc(p.name) : "Buzzer " + b.id}${b.connected ? "" : '<span class="badge lost">NO SIGNAL</span>'}<small>ID ${b.id} &middot; ${b.connected ? "seen " + b.seen_s_ago + " s ago" : "not heard for " + b.seen_s_ago + " s"}</small></span>
        ${battery(b)}${signal(b.connected ? b.rssi : null)}<button class="sbtn" data-act="cmd" data-cmd="identify" data-args='{"player":${b.id}}' title="Blink">&#10022;</button></div>`;
    }).join("");
    const ncMore = S.not_confirmed_more || 0, ncList = (S.not_confirmed || []).map(esc).join(", ");
    const warn = (S.not_confirmed || []).length || ncMore ? `<div class="sub" style="color:var(--warn)">Missed the last signal: ${ncList}${ncMore ? `${ncList ? " " : ""}+${ncMore} more` : ""}</div>` : "";
    const unknown = (S.unknown_buzzers || []).length ? `<div class="sub">${S.unknown_buzzers.length} new buzzer${S.unknown_buzzers.length === 1 ? "" : "s"} nearby: Open pairing to add ${S.unknown_buzzers.length === 1 ? "it" : "them"}</div>` : "";
    return `<details ${buzzersOpen ? "open" : ""} id="bz"><summary><h2>Buzzers &amp; batteries (${bs.length})</h2></summary>
      <div class="list" style="margin-top:8px">${rows || '<div class="sub card">No buzzers seen yet.</div>'}</div>${warn}${unknown}
      <div style="margin-top:8px">${cmdBtn("pair_mode", S.pairing_open && S.phase !== "lobby" ? "Close pairing" : "Open pairing", "ghost", { on: !(S.pairing_open && S.phase !== "lobby") })}</div></details>`;
  }

  function bottomBar() {
    if (!S || !S.quiz || showPicker) return "";
    const muted = S.sound && S.sound.muted;
    const nextCls = "primary";
    return `<div class="bar">${cmdBtn(S.paused ? "resume" : "pause", S.paused ? "<b>&#9654;</b>Go" : "<b>&#10074;&#10074;</b>Pause", "icon" + (S.paused ? " primary" : ""))}
      ${cmdBtn("mute", muted ? "<b>&#128263;</b>Unmute" : "<b>&#128264;</b>Mute", "icon", { on: !muted })}
      ${S.phase === "finished" ? confirmBtn("newgame", "new_game", "New game", "primary big") : cmdBtn("next", esc(S.next || "Next") + " &#9654;", nextCls + " big", {})}</div>`;
  }

  // ---------------------------------------------------------------- render
  function render(loginErr) {
    let h;
    if (linkState === "login" || loginErr !== undefined) h = loginView(loginErr);
    else if (!S) h = header() + '<main><div class="sub">Connecting&hellip;</div></main>';
    else if (!S.quiz || showPicker) h = header() + pickerView();
    else if (S.phase === "lobby") h = header() + lobbyView();
    else if (S.phase === "question" && S.mode) h = header() + (S.mode.type === "buzz" ? buzzView() : choiceView());
    else if (S.phase === "reveal" && S.mode) h = header() + revealView();
    else if (S.phase === "scores") h = header() + scoresView(false);
    else h = header() + scoresView(true);
    const focusName = document.activeElement && document.activeElement.id;
    app.innerHTML = h + (S && linkState !== "login" ? bottomBar() : "") + (toastMsg ? `<div class="toast">${esc(toastMsg)}</div>` : "");
    if ((editing || focusName === "ai-key" || focusName === "ai-model") && focusName && document.getElementById(focusName)) {
      const el = document.getElementById(focusName);
      el.focus();
      if (el.setSelectionRange && el.type !== "number") el.setSelectionRange(el.value.length, el.value.length);
    }
    tickTimers();
    const pwIn = document.getElementById("pw");
    if (TEST && pwIn && P.get("pw") && !triedPw) {      // headless login check with a fake test password
      triedPw = true; pwIn.value = P.get("pw"); setTimeout(login, 50);
    }
    const clicks = TEST ? P.getAll("click") : [];
    if (clicked < clicks.length && S) {
      const el = document.querySelector(clicks[clicked]);
      if (el) {
        const sel = clicks[clicked++];
        setTimeout(() => { const now = document.querySelector(sel); if (now) now.click(); render(); }, 50);   // look it up again: a render may have replaced it
      }
    }
  }

  function tickTimers() {
    if (!S || !S.mode) return;
    const elapsed = S.paused ? 0 : performance.now() - recvAt;
    document.querySelectorAll("[data-ms]").forEach(el => {
      const base = S.mode[el.dataset.ms];
      if (base != null) el.textContent = Math.ceil(Math.max(0, base - elapsed) / 1000);
    });
  }
  setInterval(tickTimers, 200);

  // ---------------------------------------------------------------- input
  app.addEventListener("input", e => {
    if (e.target.id === "ai-key") { aiKeyDraft = e.target.value; return; }
    if (e.target.id === "ai-model") { aiModelDraft = e.target.value; return; }
    if (!editing) return;
    if (e.target.id === "edit-name") editing.name = e.target.value;
    if (e.target.id === "edit-score") editing.score = e.target.value;
  });
  app.addEventListener("keydown", e => {
    if (e.key === "Enter" && e.target.id === "pw") login();
    if (e.key === "Enter" && editing) saveEdit();
  });
  app.addEventListener("toggle", e => { if (e.target.id === "bz") buzzersOpen = e.target.open; }, true);
  app.addEventListener("click", e => {
    const b = e.target.closest("[data-act]");
    if (!b) return;
    const act = b.dataset.act;
    if (act === "cmd") {
      armed = null;
      const args = JSON.parse(b.dataset.args || "{}");
      send(b.dataset.cmd, args).then(r => {
        if (b.dataset.cmd === "load_quiz" || b.dataset.cmd === "resume_game") { showPicker = false; refreshQuizzes(); render(); }
        if (r && r.warnings && r.warnings.length) toast("Loaded. Please check: " + r.warnings.join("; "));
      });
    } else if (act === "arm") {
      armed = b.dataset.key; clearTimeout(armedTimer);
      armedTimer = setTimeout(() => { armed = null; render(); }, 3000);
      render();
    } else if (act === "adj") {
      const d = +b.dataset.d;
      if (editing && editing.pid === +b.dataset.p) {
        editing.score = String((parseInt(editing.score, 10) || 0) + d);   // Save then sees no change, so nothing is added twice
        render();
      }
      send("adjust_score", { player: +b.dataset.p, delta: d });
    } else if (act === "edit") {
      const p = byId()[+b.dataset.p];
      editing = { pid: p.id, name: p.named ? p.name : "", score: String(p.score) };
      render();
      const el = document.getElementById("edit-name");
      if (el) { el.focus({ preventScroll: true }); el.closest(".pedit").scrollIntoView({ block: "center" }); }
    } else if (act === "save") saveEdit();
    else if (act === "cancel") { editing = null; render(); }
    else if (act === "update") {
      armed = null;
      GSB.postJSON("/api/system/update", {}).then(r => { sys = r; refreshSystem(); toast("Update started"); }).catch(toast);
    }
    else if (act === "power") {
      armed = null;
      const action = b.dataset.action;
      GSB.postJSON("/api/system/power", { action }).then(r => {
        sys = r; render();
        toast(action === "reboot" ? "Restarting the hub" : "Switching the hub off");
      }).catch(toast);
    }
    else if (act === "aikey") {
      const el = document.getElementById("ai-key"), key = el ? el.value : aiKeyDraft;
      aiKeyDraft = "";                             // don't keep it in the page
      if (el) el.value = "";
      aiPost("/api/ai/key", { key }, "Key saved on the hub");
    }
    else if (act === "aidel") { armed = null; aiPost("/api/ai/key/remove", {}, "Key removed"); }
    else if (act === "aimodel") {
      const model = (document.getElementById("ai-model") || {}).value || "";
      aiModelDraft = null;
      aiPost("/api/ai/model", { model }, "Model saved");
    }
    else if (act === "login") login();
    else if (act === "openpicker") { showPicker = true; refreshQuizzes(); render(); }
    else if (act === "closepicker") { showPicker = false; render(); }
  });

  function saveEdit() {
    const ed = editing, p = byId()[ed.pid];
    editing = null;
    const jobs = [];
    if (ed.name.trim() && ed.name.trim() !== p.name) jobs.push(send("rename_player", { player: ed.pid, name: ed.name.trim() }));
    const sc = parseInt(ed.score, 10);
    if (!isNaN(sc) && sc !== p.score && S.phase !== "lobby") jobs.push(send("set_score", { player: ed.pid, score: sc }));
    render();
    return Promise.all(jobs);
  }

  function login() {
    const pw = (document.getElementById("pw") || {}).value || "";
    GSB.postJSON("/api/login", { password: pw }).then(() => { linkState = true; start(); })
      .catch(err => render(String(err)));
  }

  function refreshQuizzes() {
    refreshSystem();
    refreshAi();
    return GSB.getJSON("/api/quizzes").then(r => { quizzes = r.quizzes; savedGame = r.saved_game; render(); }).catch(() => {});
  }

  let started = false;
  function start() {
    refreshQuizzes();
    if (started) return;
    started = true;
    GSB.connect("host", (state, at) => {
      S = state; recvAt = at;
      if (editing && !byId()[editing.pid]) editing = null;
      render();
    }, up => {
      if (up === "login") { linkState = "login"; started = false; render(); return; }
      if (up !== linkState) { linkState = up; render(); }
    });
  }

  // headless checks: desktop Edge can't make a window narrower than ~500 px, so draw the page in a phone-sized box
  if (TEST && P.get("vw")) {
    document.body.classList.add("frame");
    document.body.style.setProperty("--vw", P.get("vw") + "px");
    document.body.style.setProperty("--vh", (P.get("vh") || 844) + "px");
  }

  GSB.whoami().then(w => { if (w.host) start(); else { linkState = "login"; render(); } })
    .catch(() => { linkState = false; render(); });
})();
