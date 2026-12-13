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
  const isBuzz = m => m && (m.type === "buzz" || m.type === "picture_reveal");    // buzz-in kinds (Right / Wrong)
  const teamOf = p => (S && S.teams && p && p.team != null ? S.teams[p.team] || null : null);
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
    if (S && S.speed && S.mode) pos += S.speed.over ? " &middot; <b>time's up</b>" : ' &middot; <b><span data-ms="speed_left_ms"></span> s</b> left';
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
    const team = teamOf(p);
    const badges = (team && !opts.teamPick ? `<span class="badge team" style="--tc:${esc(team.color)}">${esc(team.name)}</span>` : "") +
      (!p.named && opts.lobby ? '<span class="badge">NEW</span>' : "") + (!p.connected ? '<span class="badge lost">NO SIGNAL</span>' : "") +
      (opts.out && opts.out.has(p.id) ? '<span class="badge out">OUT</span>' : "");
    const sub = `${badges}P${p.slot} ${battery(b)}${b && p.connected && S.radio.connected ? signal(b.rssi) : ""}`;
    const right = opts.lobby ? `<button class="sbtn" data-act="edit" data-p="${p.id}">${p.named ? "Rename" : "Name"}</button>`
      : `<span class="sc">${fmt(p.score)}</span>`;
    const extra = (opts.pick ? opts.pick(p) : "") + (opts.teamPick && team ? teamButton(p, team) : "") + (opts.lobby ? "" : livesCtl(p));
    const tap = opts.lobby ? "" : ` data-act="edit" data-p="${p.id}"`;   // in a game: tap the row to change score or name
    return `<div class="${cls.join(" ")}" style="--pc:${esc(p.color)}"${tap}><span class="sw"></span><span class="nm">${esc(p.name)}<small>${sub}</small></span>${extra}${right}</div>`;
  }

  // elimination: lives with - / + (for mistakes), "Bring back" for a player who is out
  function livesCtl(p) {
    const el = S.elimination;
    if (!el || el.over) return "";
    const n = (el.lives || {})[p.id] || 0;
    const adj = (d, label, cls) => `<button class="sbtn ${cls}" data-act="cmd" data-cmd="adjust_lives" data-args='${esc(JSON.stringify({ player: p.id, delta: d }))}'>${label}</button>`;
    if (n <= 0) return `<span class="lives out">OUT</span>${adj(1, "Bring<br>back", "ok")}`;
    return `${adj(-1, "&minus;", "bad big1")}<span class="lives">&#9829;${n}</span>${adj(1, "+", "ok big1")}`;
  }
  function elimCard() {
    const el = S.elimination;
    if (!el) return "";
    const pl = byId();
    if (el.over) {
      const who = el.by_team && S.teams ? el.win_teams.map(i => esc(S.teams[i].name)).join(" &amp; ") : el.winners.map(id => esc((pl[id] || {}).name || "?")).join(" &amp; ");
      return `<div class="card"><div class="lbl">Elimination &middot; decided</div><div class="q">${who ? `Winner: ${who}${el.points ? ` <span class="pts">+${fmt(el.points)}</span>` : ""}` : "Nobody left"}</div></div>`;
    }
    const lost = (el.lost_now || []).map(id => esc((pl[id] || {}).name || "?"));
    return `<div class="card"><div class="lbl">Elimination &middot; ${esc(el.left)} ${el.by_team ? "teams" : "players"} left &middot; ${el.end === "last_one" ? "last one standing wins" : "most lives after the round wins"}</div>
      <div class="sub">${el.saved ? "Everyone left missed: nobody loses a life this time." : lost.length ? `Lost a life: ${lost.join(", ")}` : "Tap &minus; / + next to the hearts to fix a mistake; Bring back lets a player in again."}</div></div>`;
  }

  // lightning bonus: who plays, the pot and the ladder
  function ltWho() {
    const lt = S.lightning, pl = byId();
    if (lt.team != null && S.teams && S.teams[lt.team]) return S.teams[lt.team].name;
    return pl[lt.player] ? pl[lt.player].name : null;
  }
  function ltCard() {
    const lt = S.lightning;
    const res = { won: `Won: +${fmt(lt.awarded)}`, kept: `Wrong: keeps +${fmt(lt.awarded)}`, lost: `Wrong: the pot (${fmt(lt.pot)}) is lost` }[lt.result] || "";
    return `<div class="card stat"><div><div class="big-num">${fmt(lt.pot)}</div><div class="sub">${lt.over ? res : `pot &middot; next right: ${fmt(lt.next_pot)}`}</div></div>
      <div><div class="big-num">${esc(lt.right)}<small>/${esc(lt.questions)}</small></div><div class="sub">right &middot; ${esc(ltWho() || "nobody")} plays</div></div></div>`;
  }
  function lightningIntroView() {
    const lt = S.lightning, pl = byId(), team = !!S.teams;
    let h = "<main>" + questionCard();
    h += `<div class="card"><div class="lbl">Lightning bonus &middot; ${esc(lt.questions)} questions &middot; ${esc(lt.time_s)} s each</div>
      <div class="q">${ltWho() ? `${esc(ltWho())} plays` : `Pick the ${team ? "team" : "player"} who plays`}</div>
      <div class="sub">${lt.pick === "leader" ? `The ${team ? "leading team" : "leader"} is picked; tap another to change. ` : ""}The question stays hidden until you start.</div></div>`;
    h += cmdBtn("open_buzzers", "&#9889; Start the bonus", "primary huge");
    h += `<h2>Who plays</h2><div class="list">`;
    if (team) h += S.teams.map(t => `<div class="prow tteam ${lt.team === t.index ? "pickon" : ""}" style="--pc:${esc(t.color)}"><span class="sw"></span><span class="nm">${esc(t.name)}<small>${fmt(t.score)} points</small></span>
      ${cmdBtn("lightning_pick", lt.team === t.index ? "&#10003; Plays" : "Pick", "sbtn" + (lt.team === t.index ? " ok" : ""), { team: t.index }).replace('class="btn ', 'class="')}</div>`).join("");
    else h += (S.ranking || []).map(id => pl[id]).filter(Boolean).map(p => `<div class="prow ${lt.player === p.id ? "pickon" : ""}" style="--pc:${esc(p.color)}"><span class="sw"></span><span class="nm">${esc(p.name)}<small>${fmt(p.score)} points</small></span>
      ${cmdBtn("lightning_pick", lt.player === p.id ? "&#10003; Plays" : "Pick", "sbtn" + (lt.player === p.id ? " ok" : ""), { player: p.id }).replace('class="btn ', 'class="')}</div>`).join("");
    h += "</div>" + confirmBtn("skip", "skip", "Skip question", "ghost");
    return h + buzzersSection() + "</main>";
  }

  // teams: tap a player's team to move them to the next team (not during a question)
  function teamButton(p, team) {
    const next = (team.index + 1) % S.teams.length;
    return `<button class="sbtn tbtn" style="--tc:${esc(team.color)}" data-act="cmd" data-cmd="set_team" data-args='${esc(JSON.stringify({ player: p.id, team: next }))}' title="Move to the next team">${esc(team.name)}</button>`;
  }

  // the team scores with -100 / +100 (team points), or in the lobby the teams and "Shuffle teams"
  function teamsCard(lobby) {
    if (!S.teams) return "";
    const pl = byId();
    const order = lobby ? S.teams.map(t => t.index) : (S.team_ranking || []);
    const rows = order.map(i => S.teams[i]).map(t => {
      const names = t.members.map(id => pl[id] ? esc(pl[id].name) : "").filter(Boolean).join(", ");
      const sub = `${t.members.length} player${t.members.length === 1 ? "" : "s"}${names ? " &middot; " + names : ""}`;
      const right = lobby ? "" : `${cmdBtn("adjust_team_score", "&minus;100", "sbtn bad", { team: t.index, delta: -100 }).replace('class="btn ', 'class="')}
        <span class="sc">${fmt(t.score)}</span>${cmdBtn("adjust_team_score", "+100", "sbtn ok", { team: t.index, delta: 100 }).replace('class="btn ', 'class="')}`;
      return `<div class="prow tteam" style="--pc:${esc(t.color)}"><span class="sw"></span><span class="nm">${esc(t.name)}<small>${sub}</small></span>${right}</div>`;
    }).join("");
    const how = S.team_pick === "buttons" ? "Players press A-D on their buzzer to pick a team. Tap a team name below to move someone."
      : "New players go to the smallest team. Tap a team name below to move someone.";
    return `<h2>Teams${lobby ? "" : ' <span class="hint">-100 / +100 for the whole team</span>'}</h2>${lobby ? `<div class="sub" style="margin-bottom:8px">${how}</div>` : ""}
      <div class="list">${rows}</div>${lobby ? `<div style="margin-top:8px">${confirmBtn("shuffle", "shuffle_teams", "Shuffle teams", "ghost")}</div>` : ""}`;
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
    h += teamsCard(true);
    h += `<h2>Players (${ps.length})</h2><div class="list">${ps.map(p => playerRow(p, { lobby: true, teamPick: true })).join("") || '<div class="sub card">Nobody yet. Ask the players to press their buzzers.</div>'}</div>`;
    return h + buzzersSection() + "</main>";
  }

  function questionCard() {
    const q = S.question;
    let opts = "";
    const near = new Set(q.type === "number" ? q.near || [] : []);
    if (q.type === "choice" || q.type === "number") opts = '<div class="opts">' + (q.options || []).map((o, i) => {
      const k = "ABCD"[i];
      const n = S.mode && S.mode.split ? `<span class="n">${S.mode.split[k] || 0}</span>` : "";
      return `<div class="opt ${k === q.correct ? "right" : near.has(k) ? "near" : ""}"><span class="k">${k}</span>${esc(o)}${near.has(k) ? '<span class="nearword">next to it</span>' : ""}${n}</div>`;
    }).join("") + "</div>";
    let ans = "";
    if ((q.type === "buzz" || q.type === "picture_reveal" || q.type === "number") && q.answer != null && q.answer !== "") ans = `<div class="answer">Answer: ${esc(q.answer)}</div>`;
    if (q.type === "truefalse") ans = `<div class="answer">Answer: ${q.correct ? "TRUE" : "FALSE"}</div>`;
    const pic = q.picture && S.quiz ? `<img class="qpic" alt="" src="/media/${encodeURIComponent(S.quiz.id)}/${q.picture.split("/").map(encodeURIComponent).join("/")}">` : "";
    let kind = { buzz: "Buzz-in", choice: "Multiple choice", truefalse: "True / false", number: "Closest number", picture_reveal: "Picture reveal" }[q.type];
    if (S.mode && S.mode.wager) kind = "Final wager &middot; " + kind;
    if (S.lightning) kind = `Lightning bonus &middot; question ${esc(Math.min(S.lightning.count, S.lightning.questions))} of ${esc(S.lightning.questions)} &middot; ` + kind;
    if (S.elimination) kind = "Elimination &middot; " + kind;
    if (S.speed) kind = `Speed round &middot; question ${esc(S.speed.count)} &middot; ` + kind;
    const cat = S.mode && S.mode.wager ? `<div class="sub">Category: <b>${esc(S.mode.wager.category)}</b></div>` : "";
    return `<div class="card"><div class="lbl">${esc(S.quiz.round_title)} &middot; ${kind}${q.points != null ? " &middot; " + esc(q.points) + " pts" : ""}</div>
      ${cat}<div class="q">${esc(q.text)}</div>${pic}${opts}${ans}${q.notes ? `<div class="notes">Note: ${esc(q.notes)}</div>` : ""}
      ${q.sound ? `<div style="margin-top:10px">${cmdBtn("play_sound", "&#9835; Play the sound again", "")}</div>` : ""}</div>`;
  }

  function buzzView() {
    const m = S.mode, pl = byId(), out = new Set(m.locked_out || []);
    let h = "<main>" + questionCard() + (S.lightning ? ltCard() : "") + elimCard();
    if (m.reveal) {
      const r = m.reveal;
      h += `<div class="card rvstat"><div><div class="big-num">${esc(r.step)}<small>/${esc(r.steps)}</small></div><div class="sub">picture step${r.running ? "" : " (stopped)"}</div></div>
        <div><div class="big-num">${esc(r.points_now)}</div><div class="sub">${m.state === "buzzed" ? "points for this answer" : "points now"}</div></div></div>`;
    }
    if (m.state === "buzzed" && pl[m.winner]) {
      const w = pl[m.winner];
      const q = (m.queue || []).slice(0, 3).filter(x => pl[x.player]).map(x => x.late
        ? `<b>${esc(pl[x.player].name)}</b> <span class="late">pressed first (${(x.earlier_ms / 1000).toFixed(2)} s), signal came late</span>`
        : `<b>${esc(pl[x.player].name)}</b> +${(x.gap_ms / 1000).toFixed(2)} s`);
      const steal = m.steal && m.steal.on;
      if (steal) h += `<div class="steal">Steal: ${esc(m.steal.points)} pts${m.steal.tries_left > 1 ? ` &middot; ${m.steal.tries_left} tries left` : ""}</div>`;
      h += `<div class="buzz" style="--pc:${esc(w.color)}"><span class="nm">${esc(w.name)}</span><span class="t">${m.countdown_ms != null ? '<span data-ms="countdown_ms"></span>s' : m.time_up ? "TIME" : ""}</span></div>`;
      if (q.length) h += `<div class="queue">${steal ? "Next to steal" : "Next in line"}: ${q.join(" &middot; ")}</div>`;
      h += `<div class="row2">${cmdBtn("judge_right", "&#10003; Right", "ok huge")}${cmdBtn("judge_wrong", "&#10007; Wrong", "bad huge")}</div>`;
      h += S.lightning ? confirmBtn("skip", "skip", "Skip question (the pot stays)", "ghost")
        : `<div class="row2">${cmdBtn("reveal", "Reveal answer", "")}${confirmBtn("skip", "skip", "Skip question", "ghost")}</div>`;
    } else if (m.state === "waiting") {
      h += cmdBtn("open_buzzers", "Open the buzzers", "primary huge");
      h += `<div class="row2">${cmdBtn("reveal", "Reveal answer", "")}${confirmBtn("skip", "skip", "Skip question", "ghost")}</div>`;
    } else {
      h += `<div class="waiting">${m.steal ? "Open for a steal" : "Buzzers open"}<small>${m.time_left_ms != null ? 'Time left <span data-ms="time_left_ms"></span> s &middot; ' : ""}waiting for the first buzz&hellip;</small></div>`;
      h += `<div class="row2">${cmdBtn("reveal", "Reveal answer", "big")}${confirmBtn("skip", "skip", "Skip question", "ghost big")}</div>`;
    }
    if (m.attempts && m.attempts.length) h += `<div class="sub">Tried: ${m.attempts.map(a => `${esc((pl[a.player] || {}).name || "?")} ${a.steal ? " (steal)" : ""} ${a.right ? "&#10003;" : "&#10007;"}`).join(", ")}</div>`;
    h += teamsCard(false);
    h += `<h2>Players <span class="hint">tap to change points</span></h2><div class="list">${(S.players || []).map(p => playerRow(p, { out })).join("")}</div>`;
    return h + buzzersSection() + "</main>";
  }

  // final wager: who bet what (the host sees the bets, the big screen doesn't until the reveal)
  function betsList() {
    const w = S.mode.wager, st = w.stakes || {}, pl = byId();
    const bet = key => {
      const x = st[key];
      if (!x || !x.btn) return `<span class="pick none">&ndash;</span><span class="pts" style="min-width:110px;text-align:right">${x ? "no bet" : ""}</span>`;
      return `<span class="pick ${x.btn}">${x.btn}</span><span class="pts" style="min-width:110px;text-align:right">${esc(x.pct)}% = ${fmt(x.points)}</span>`;
    };
    let rows;
    if (w.by_team && S.teams) {
      rows = S.teams.map(t => `<div class="prow tteam" style="--pc:${esc(t.color)}"><span class="sw"></span><span class="nm">${esc(t.name)}<small>${fmt(t.score)} points</small></span>${bet(t.index)}</div>`).join("");
    } else {
      rows = (S.players || []).map(p => playerRow(p, { pick: q => bet(q.id) })).join("");
    }
    return `<h2>Bets <span class="hint">${w.by_team ? "one per team, " : ""}secret on the big screen</span></h2><div class="list">${rows}</div>`;
  }

  function wagerView() {
    const m = S.mode, w = m.wager, betting = w.phase === "betting";
    let h = "<main>" + questionCard();
    h += `<div class="card stat"><div><div class="big-num">${w.bet_count}/${w.bet_total}</div><div class="sub">${w.by_team ? "teams have bet" : "have bet"}</div></div>
      <div><div class="big-num">${betting ? '<span data-ms="time_left_ms"></span>' : "&#10003;"}</div><div class="sub">${betting ? "seconds to bet" : "bets are closed"}</div></div></div>`;
    h += cmdBtn("open_buzzers", betting ? "End the bets &amp; show the question" : "Show the question", "primary huge");
    h += confirmBtn("skip", "skip", "Skip question (no points)", "ghost");
    return h + betsList() + teamsCard(false) + buzzersSection() + "</main>";
  }

  function choiceView() {
    const m = S.mode;
    if (m.wager && m.wager.phase !== "question") return wagerView();
    const picks = m.picks || {};
    let h = "<main>" + questionCard() + (S.lightning ? ltCard() : "") + elimCard();
    h += `<div class="card stat"><div><div class="big-num">${m.answered_count}/${m.players_total}</div><div class="sub">answered</div></div>
      <div><div class="big-num">${m.state === "open" ? '<span data-ms="time_left_ms"></span>' : "0"}</div><div class="sub">${m.state === "open" ? "seconds left" : "time is up"}</div></div></div>`;
    h += cmdBtn("reveal", m.state === "open" ? "End &amp; reveal now" : "Reveal the answer", "primary huge");
    h += confirmBtn("skip", "skip", "Skip question (no points)", "ghost");
    const pick = p => { const k = picks[p.id]; return `<span class="pick ${k || "none"}">${k || "&ndash;"}</span>`; };
    h += teamsCard(false);
    h += `<h2>Answers${m.wager && m.wager.by_team ? ' <span class="hint">one per team</span>' : ""}</h2><div class="list">${(S.players || []).map(p => playerRow(p, { pick })).join("")}</div>`;
    if (m.wager) h += betsList();
    return h + buzzersSection() + "</main>";
  }

  function revealView() {
    const m = S.mode, pl = byId();
    let h = "<main>" + questionCard() + (S.lightning ? ltCard() : "") + elimCard();
    if (isBuzz(m)) {
      const r = (m.attempts || []).find(a => a.right);
      const rt = r && teamOf(pl[r.player]);
      h += `<div class="card"><div class="lbl">Result</div><div class="q">${m.skipped ? "Skipped" : r && pl[r.player] ? `${rt ? esc(rt.name) + " &middot; " : ""}${esc(pl[r.player].name)} <span class="pts">+${esc(r.steal && m.steal ? m.steal.points : S.question.points)}</span>` : "Nobody got it"}</div></div>`;
      h += teamsCard(false);
      h += `<h2>Players <span class="hint">tap to change points</span></h2><div class="list">${(S.players || []).map(p => playerRow(p, {})).join("")}</div>`;
    } else {
      const res = m.results || {};
      if (m.team_results && S.teams) {
        const way = { sum: "members added up", average: "members' average", best: "best member", wager: "bets won and lost" }[m.team_score_way] || "";
        h += `<div class="card"><div class="lbl">Team points this question${way ? ` (${way})` : ""}</div><div class="q">${S.teams.map(t => {
          const v = m.team_results[t.index] || 0;
          return `<span style="color:${esc(t.color)}">${esc(t.name)}</span> ${v > 0 ? "+" : ""}${fmt(v)}`;
        }).join(" &middot; ")}</div></div>`;
      }
      h += teamsCard(false);
      const pick = p => {
        const x = res[p.id];
        if (!x) return '<span class="pick none">&ndash;</span>';
        return `<span class="pick ${x.btn || "none"}">${x.btn || "&ndash;"}</span><span class="pts ${x.points < 0 ? "neg" : ""}" style="min-width:48px;text-align:right">${x.points > 0 ? "+" : ""}${x.points || ""}</span>`;
      };
      h += `<h2>Results</h2><div class="list">${(S.players || []).map(p => playerRow(p, { pick })).join("")}</div>`;
      if (m.wager) h += betsList();
    }
    return h + buzzersSection() + "</main>";
  }

  function scoresView(final) {
    const pl = byId(), n = S.next_round;
    const nextWhat = n && ({
      speed: `speed round, ${esc(n.seconds)} s on the clock. The questions follow each other by themselves.`,
      wager: "final wager. Players bet first, then answer.",
      elimination: `elimination, ${esc(n.lives)} ${n.lives === 1 ? "life" : "lives"} each. A wrong answer costs a life.`,
      lightning: `lightning bonus, ${esc(n.questions)} questions for one ${S.teams ? "team" : "player"}${n.team != null && S.teams && S.teams[n.team] ? ` (${esc(S.teams[n.team].name)})` : n.player != null && pl[n.player] ? ` (${esc(pl[n.player].name)})` : ": you pick who plays"}.`,
    }[n.kind]);
    let h = "<main>" + (S.elimination ? elimCard() : "") + (n && !final ? `<div class="card"><div class="lbl">Up next</div><div class="q">${esc(n.title)}: ${nextWhat || ""}</div></div>` : "") + teamsCard(false);
    h += `<h2>${S.teams ? "Players" : final ? "Final scores" : "Scoreboard on screen"}${S.teams ? ' <span class="hint">tap a team name to move someone</span>' : ""}</h2><div class="list">${(S.ranking || []).map(id => playerRow(pl[id], { teamPick: !!S.teams })).join("")}</div>`;
    if (final) h += `<div class="row2">${cmdBtn("lobby", "Back to lobby", "")}${btn("openpicker", "Another quiz", "ghost")}</div>`;
    return h + buzzersSection() + "</main>";
  }

  // range test: the radio pings one buzzer 20 times a second; one report a second. Numbers are dBm
  // (closer to 0 = stronger). rssi_min / rssi_avg come from newer radio firmware only.
  function rangeWord(dbm, loss) {
    if (dbm == null) return ["No answer", "bad"];
    if (loss != null && loss >= 30) return ["Losing signals", "bad"];
    if (dbm > -67) return ["Strong", "ok"];
    if (dbm > -75) return ["Good", "ok"];
    if (dbm > -85) return ["Weak", "warn"];
    return ["Too weak", "bad"];
  }

  function rangeCard() {
    const rt = S.range_test;
    if (!rt) return "";
    const p = byId()[rt.buzzer], last = rt.last || {};
    const dbm = v => v == null ? "&ndash;" : `${v}<small> dBm</small>`;
    const now = last.rssi_avg != null ? last.rssi_avg : last.rssi;
    const [word, cls] = rt.reports ? rangeWord(now, last.loss_pct) : ["Waiting for the first report", ""];
    let h = `<div class="card range" id="range-card"><div class="lbl">Signal test &middot; ${p ? esc(p.name) : "Buzzer " + rt.buzzer}
      &middot; ${rt.running ? `${rt.s_left} s left` : "finished"}</div>
      <div class="rword ${cls}" id="rt-word">${word}</div><div class="rgrid">
      <div><div class="rv" id="rt-avg">${dbm(now)}</div><div class="sub">${rt.has_min_avg ? "average this second" : "hub hears buzzer"}</div></div>`;
    if (rt.has_min_avg) h += `<div><div class="rv" id="rt-min">${dbm(last.rssi_min)}</div><div class="sub">lowest this second</div></div>`;
    h += `<div><div class="rv" id="rt-b">${dbm(last.rssi_b)}</div><div class="sub">buzzer hears hub</div></div>
      <div><div class="rv" id="rt-loss">${last.loss_pct == null ? "&ndash;" : last.loss_pct + "<small> %</small>"}</div><div class="sub">lost</div></div></div>`;
    const hist = (rt.history || []).filter(v => v != null);
    if (hist.length) h += '<div class="rhist">' + rt.history.map(v => `<i style="height:${v == null ? 0 : Math.max(4, Math.min(100, (v + 100) * 2))}%" class="${v == null ? "" : rangeWord(v)[1]}"></i>`).join("") + "</div>";
    if (rt.reports) h += `<div class="sub" id="rt-sum">Whole test (${rt.reports} s): ${rt.avg != null ? `average ${rt.avg} dBm, lowest ${rt.worst_min} dBm, ` : ""}${rt.loss_avg != null ? rt.loss_avg + " % lost" : ""}</div>`;
    if (!rt.has_min_avg && rt.reports) h += '<div class="sub">This radio firmware sends no average / lowest values. Update the hub for them.</div>';
    h += `<div class="row2" style="margin-top:10px">${rt.running ? cmdBtn("range_test", "Stop the test", "", { buzzer: rt.buzzer, seconds: 0 })
      : S.phase !== "question" ? cmdBtn("range_test", "Test again", "", { buzzer: rt.buzzer }) : ""}</div></div>`;
    return h;
  }

  function buzzersSection() {
    const bs = S.buzzers || [], pl = byId();
    const canTest = S.phase !== "question";      // the test fills the radio channel
    const rows = bs.map(b => {
      const p = pl[b.id];
      return `<div class="prow ${b.connected ? "" : "lost"}" style="--pc:${esc(p ? p.color : "#555")}"><span class="sw"></span>
        <span class="nm">${p ? esc(p.name) : "Buzzer " + b.id}${b.connected ? "" : '<span class="badge lost">NO SIGNAL</span>'}<small>ID ${b.id} &middot; ${b.connected ? "seen " + b.seen_s_ago + " s ago" : "not heard for " + b.seen_s_ago + " s"}</small></span>
        ${battery(b)}${signal(b.connected ? b.rssi : null)}${canTest ? `<button class="sbtn" data-act="cmd" data-cmd="range_test" data-args='{"buzzer":${b.id}}' title="Signal test">Test</button>` : ""}<button class="sbtn" data-act="cmd" data-cmd="identify" data-args='{"player":${b.id}}' title="Blink">&#10022;</button></div>`;
    }).join("");
    const ncMore = S.not_confirmed_more || 0, ncList = (S.not_confirmed || []).map(esc).join(", ");
    const warn = (S.not_confirmed || []).length || ncMore ? `<div class="sub" style="color:var(--warn)">Missed the last signal: ${ncList}${ncMore ? `${ncList ? " " : ""}+${ncMore} more` : ""}</div>` : "";
    const unknown = (S.unknown_buzzers || []).length ? `<div class="sub">${S.unknown_buzzers.length} new buzzer${S.unknown_buzzers.length === 1 ? "" : "s"} nearby: Open pairing to add ${S.unknown_buzzers.length === 1 ? "it" : "them"}</div>` : "";
    return `<details ${buzzersOpen ? "open" : ""} id="bz"><summary><h2>Buzzers &amp; batteries (${bs.length})</h2></summary>
      ${rangeCard()}<div class="list" style="margin-top:8px">${rows || '<div class="sub card">No buzzers seen yet.</div>'}</div>${warn}${unknown}
      <div style="margin-top:8px">${cmdBtn("pair_mode", S.pairing_open && S.phase !== "lobby" ? "Close pairing" : "Open pairing", "ghost", { on: !(S.pairing_open && S.phase !== "lobby") })}</div></details>`;
  }

  function bottomBar() {
    if (!S || !S.quiz || showPicker) return "";
    const muted = S.sound && S.sound.muted;
    return `<div class="bar">${cmdBtn(S.paused ? "resume" : "pause", S.paused ? "<b>&#9654;</b>Go" : "<b>&#10074;&#10074;</b>Pause", "icon" + (S.paused ? " primary" : ""))}
      ${cmdBtn("mute", muted ? "<b>&#128263;</b>Unmute" : "<b>&#128264;</b>Mute", "icon", { on: !muted })}
      ${S.phase === "finished" ? confirmBtn("newgame", "new_game", "New game", "primary big") : cmdBtn("next", esc(S.next || "Next") + " &#9654;", "primary big", {})}</div>`;
  }

  // ---------------------------------------------------------------- render
  function render(loginErr) {
    let h;
    if (linkState === "login" || loginErr !== undefined) h = loginView(loginErr);
    else if (!S) h = header() + '<main><div class="sub">Connecting&hellip;</div></main>';
    else if (!S.quiz || showPicker) h = header() + pickerView();
    else if (S.phase === "lobby") h = header() + lobbyView();
    else if (S.phase === "question" && S.mode && S.lightning && S.mode.state === "intro") h = header() + lightningIntroView();
    else if (S.phase === "question" && S.mode) h = header() + (isBuzz(S.mode) ? buzzView() : choiceView());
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
