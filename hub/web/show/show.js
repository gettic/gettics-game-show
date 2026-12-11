/* The big-screen show page. Renders the server's snapshot; the server keeps all game state.
   URL options: ?test=1 (no sound, no animation), ?once=1 (one snapshot, for headless screenshots),
   ?snap=<url> (render a stored snapshot, for previews). */
"use strict";

(() => {
  const P = GSB.params;
  const PREVIEW = P.get("preview") === "1";
  const TEST = P.get("test") === "1" || PREVIEW;
  const stage = document.getElementById("stage");
  const screen = document.getElementById("screen");
  const overlay = document.getElementById("overlay");
  const esc = GSB.esc;
  stage.classList.add(TEST ? "test" : "anim");

  let S = null, prev = null, recvAt = 0, linkUp = true, themeName = "primetime", theme = null, toastMsg = "", toastTimer = 0;
  const sounds = {};
  const SHAPES = {
    star: '<polygon points="50,6 61,38 95,38 67,58 78,92 50,71 22,92 33,58 5,38 39,38"/>',
    hexagon: '<polygon points="50,6 88,28 88,72 50,94 12,72 12,28"/>',
    heart: '<path d="M50 90 L14 52 C4 41 6 22 22 16 C34 12 44 18 50 28 C56 18 66 12 78 16 C94 22 96 41 86 52 Z"/>',
    plus: '<polygon points="40,8 60,8 60,40 92,40 92,60 60,60 60,92 40,92 40,60 8,60 8,40 40,40"/>',
  };
  const DEFAULT_SHAPES = { A: "star", B: "hexagon", C: "heart", D: "plus" };

  // ---------------------------------------------------------------- scaling (stage is always 1920x1080)
  function fit() {
    const k = Math.min(innerWidth / 1920, innerHeight / 1080);
    stage.style.transform = `translate(${(innerWidth - 1920 * k) / 2}px, ${(innerHeight - 1080 * k) / 2}px) scale(${k})`;
  }
  addEventListener("resize", fit);
  fit();

  // ---------------------------------------------------------------- theme
  function loadTheme(name) {
    if (name === themeName && theme) return;
    themeName = name;
    document.getElementById("theme-css").href = `../themes/${encodeURIComponent(name)}/theme.css`;
    if (PREVIEW) { theme = {}; return; }      // editor preview (maybe opened from a folder: no fetch there)
    fetch(`../themes/${encodeURIComponent(name)}/theme.json`).then(r => r.json()).then(t => {
      theme = t;
      if (!TEST) for (const [k, f] of Object.entries(t.sounds || {})) {
        const a = new Audio(`../themes/${encodeURIComponent(name)}/${f}`);
        a.preload = "auto";
        sounds[k] = a;
      }
    }).catch(() => { theme = {}; });
  }
  function shapeOf(letter) {
    const a = theme && theme.answers && theme.answers[letter];
    return (a && a.shape) || DEFAULT_SHAPES[letter] || "star";
  }
  function play(name) {
    if (TEST || !S || !S.sound || !S.sound.on) return;
    const a = sounds[name];
    if (!a) return;
    try { a.volume = Math.max(0, Math.min(1, (S.sound.volume || 80) / 100)); a.currentTime = 0; a.play().catch(() => {}); } catch (e) { /* ignore */ }
  }

  // ---------------------------------------------------------------- helpers
  const byId = () => Object.fromEntries((S.players || []).map(p => [p.id, p]));
  const nameClass = n => (n.length > 12 ? "xlong" : n.length > 8 ? "long" : "");
  const textClass = t => (t.length > 160 ? "xlong" : t.length > 90 ? "long" : "");
  const pcVars = p => `--pc:${esc(p.color)};--pc-a:${esc(p.color)}66`;

  function topbar(extra) {
    const q = S.quiz;
    if (!q || q.round_index == null) return "";
    const r = q.rounds[q.round_index];
    const pts = S.question && S.question.points != null ? `<span>&middot;</span><span class="pill">${esc(S.question.points)} pts</span>` : "";
    return `<div class="top"><div class="rule"></div><span>${esc(q.round_title)} &nbsp;&middot;&nbsp; Question ${q.question_index + 1} of ${r.questions}</span>${extra || ""}${pts}<div class="rule"></div></div>`;
  }

  // the editor preview passes its own addresses for pictures that aren't on the hub yet
  function mediaUrl(path) {
    if (S.media_urls && S.media_urls[path]) return S.media_urls[path];
    return `../media/${encodeURIComponent(S.quiz.id)}/${path.split("/").map(encodeURIComponent).join("/")}`;
  }

  // a question's own sound clip: plays when the question appears, and again when the host asks (sound.replay)
  let clip = null, clipFor = null;
  function questionSound(a, b) {
    const q = b.question, live = b.phase === "question" || b.phase === "reveal";
    const key = q && q.sound && live ? q.id + "|" + q.sound : null;
    const again = a && key && clipFor === key && (b.sound || {}).replay > ((a.sound || {}).replay || 0);
    if (key !== clipFor || again) {
      if (clip && !again) { clip.pause(); clip = null; }
      clipFor = key;
      if (!key || TEST || !b.sound || !b.sound.on) return;
      if (!clip) clip = new Audio(mediaUrl(q.sound));
      try { clip.volume = Math.max(0, Math.min(1, (b.sound.volume || 80) / 100)); clip.currentTime = 0; clip.play().catch(() => {}); } catch (e) { /* ignore */ }
    }
  }

  function qplate(size) {
    const q = S.question;
    const pic = q.picture && S.quiz ? `<img class="qpic" alt="" src="${esc(mediaUrl(q.picture))}">` : "";
    const txt = q.text ? `<span class="qtext ${textClass(q.text)}">${esc(q.text)}</span>` : "";
    return `<div class="plate qplate ${size || ""}"><div class="in">${pic}${txt}</div></div>`;
  }

  function chips(opt) {
    opt = opt || {};
    const ps = S.players || [];
    return `<div class="chips ${ps.length > 10 ? "many" : ""}">` + ps.map(p => {
      const cls = ["chip"];
      if (opt.on && opt.on.has(p.id)) cls.push("on");
      if (opt.out && opt.out.has(p.id)) cls.push("out");
      if (!p.connected) cls.push("lost");
      let tail = "";
      if (opt.tick && opt.tick.has(p.id)) tail = '<span class="tick">&#10003;</span>';
      if (opt.pts && opt.pts[p.id] != null && opt.pts[p.id] !== 0) {
        const v = opt.pts[p.id];
        tail = `<span class="pts ${v < 0 ? "neg" : ""}">${v > 0 ? "+" : ""}${v}</span>`;
      }
      if (!p.connected) tail = '<span class="pts">&#9888; no signal</span>';
      return `<div class="${cls.join(" ")}" style="${pcVars(p)}">${esc(p.name)}${tail}</div>`;
    }).join("") + "</div>";
  }

  function ring(kind, msKey, totalKey) {
    const r = kind === "big" ? 160 : 88, size = kind === "big" ? 380 : 200, c = size / 2, sw = kind === "big" ? 14 : 8;
    const circ = 2 * Math.PI * r;
    return `<div class="ring ${kind}" data-ms="${msKey}" data-total="${totalKey}" data-circ="${circ.toFixed(1)}">
      <svg viewBox="0 0 ${size} ${size}"><circle class="ring-face" cx="${c}" cy="${c}" r="${c - 4}" stroke-width="2"/>
      <circle class="ring-bg" cx="${c}" cy="${c}" r="${r}" fill="none" stroke-width="${sw}"/>
      <circle class="ring-fg" cx="${c}" cy="${c}" r="${r}" fill="none" stroke-width="${sw}" stroke-dasharray="${circ.toFixed(1)}" stroke-dashoffset="0" transform="rotate(-90 ${c} ${c})"/></svg>
      <div class="num"></div></div>`;
  }

  function shapeSvg(letter) {
    return `<svg class="shape" viewBox="0 0 100 100"><g fill="url(#gw)" stroke="rgba(255,255,255,.9)" stroke-width="1.5" stroke-linejoin="round">${SHAPES[shapeOf(letter)]}</g></svg>`;
  }

  // ---------------------------------------------------------------- screens
  function lobby() {
    const ps = S.players || [];
    const many = ps.length > 10;
    const slotsN = Math.max(many ? 12 : 10, ps.length);
    let slots = "";
    for (let i = 0; i < slotsN; i++) {
      const p = ps[i];
      if (p) slots += `<div class="slot ${S.v && !TEST ? "pop" : ""}" style="${pcVars(p)}"><span class="num">PLAYER ${p.slot}</span><span class="nm">${esc(p.name)}</span>${p.named ? "" : '<span class="new">NEW</span>'}<div class="bar"></div></div>`;
      else slots += '<div class="slot empty"><span class="nm">waiting&hellip;</span></div>';
    }
    const fixed = S.join_mode === "fixed_numbers";
    const hint = !S.quiz ? "Load a quiz on the host page" : fixed ? "Buzzers ready" : 'Press your buzzer to <span class="metal">join</span>!';
    return `<div class="lobby-title"><div class="brand-small metal">GETTIC'S</div><div class="brand-big metal">GAME SHOW</div>
      <div class="rule"></div><div class="quiz">${S.quiz ? esc(S.quiz.title) : ""}</div></div>
      <div class="join-hint">${hint}</div>
      <div class="slots ${many ? "many" : ""}">${slots}</div>
      ${S.host_url ? `<div class="host-hint">Host page: <b>${esc(S.host_url)}</b></div>` : ""}`;
  }

  function buzzQuestion() {
    const m = S.mode;
    const out = new Set(m.locked_out || []);
    if (m.state === "buzzed") return buzzed();
    let mid = "";
    if (m.state === "waiting") mid = '<div class="wait-pill">GET READY</div>';
    else if (m.open) mid = '<div class="open-pill">BUZZ IN!</div>';
    const tl = m.time_left_ms != null && m.open ? `<div class="timeleft"><span data-ms="time_left_ms" class="secs"></span> s left</div>` : "";
    return topbar() + qplate("tall") + mid + tl + chips({ out });
  }

  function buzzed() {
    const m = S.mode, pl = byId(), w = pl[m.winner];
    if (!w) return topbar() + qplate("tall");
    const q = (m.queue || []).slice(0, 3).map(x => !pl[x.player] ? "" : x.late ? `<b>${esc(pl[x.player].name)}</b>`
      : `<b>${esc(pl[x.player].name)}</b> +${(x.gap_ms / 1000).toFixed(2)} s`).filter(Boolean);
    const next = q.length ? `<div class="nextline">Next in line &nbsp; ${q.join(" &nbsp;&middot;&nbsp; ")}</div>` : "";
    const timer = m.countdown_ms != null ? ring("big", "countdown_ms", "countdown_total_ms") :
      (m.time_up ? '<div class="ring big"><div class="num done">TIME</div></div>' : "");
    return `<div class="playerlight" style="${pcVars(w)}"></div>` + topbar() + qplate("small") +
      `<div class="band" style="${pcVars(w)}"></div><div class="bname silver pop ${nameClass(w.name)}">${esc(w.name)}</div>
       <div class="btag metal">Buzzed in first</div>` + timer + next + chips({ on: new Set([w.id]), out: new Set(m.locked_out || []) });
  }

  function choiceButtons() {
    const m = S.mode;
    if (m.type === "truefalse") return [[m.true_button, "TRUE"], [m.false_button, "FALSE"]];
    return (m.buttons || []).map((b, i) => [b, (S.question.options || [])[i] || ""]);
  }

  function choiceScreen(revealed) {
    const m = S.mode, q = S.question;
    const correct = q.type === "truefalse" ? (q.correct ? m.true_button : m.false_button) : q.correct;
    const split = revealed ? m.split : null;
    const answers = choiceButtons().map(([b, text]) => {
      const cls = ["ans", b.toLowerCase()];
      let tail = "";
      if (revealed) {
        cls.push(b === correct ? "right" : "dim");
        if (split) tail += `<span class="count">${split[b] || 0}</span>`;
        if (b === correct) tail += '<span class="mark">&#10003;</span>';
      }
      return `<div class="${cls.join(" ")}"><div class="in"><span class="key">${esc(b)}</span>${shapeSvg(b)}<span class="t ${text.length > 24 ? "long" : ""}">${esc(text)}</span>${tail}</div></div>`;
    }).join("");
    const answered = new Set(m.answered || []);
    const left = revealed ? "" : (m.state === "open" ? ring("side", "time_left_ms", "time_total_ms") : '<div class="ring side"><div class="num done">TIME</div></div>');
    const count = `<div class="answered"><div class="big">${m.answered_count}<em>/${m.players_total}</em></div><div class="lab">ANSWERED</div></div>`;
    const pts = {};
    if (revealed && m.results) for (const [pid, r] of Object.entries(m.results)) pts[pid] = r.points;
    return topbar() + left + qplate() + count +
      `<div class="answers ${q.type === "truefalse" ? "two" : ""}">${answers}</div>` +
      chips(revealed ? { pts, on: new Set(Object.keys(pts).map(Number).filter(k => pts[k] > 0)) } : { tick: answered });
  }

  function buzzReveal() {
    const m = S.mode, q = S.question, pl = byId();
    const right = (m.attempts || []).find(a => a.right);
    let line;
    if (m.skipped) line = "Question skipped";
    else if (right && pl[right.player]) line = `${esc(pl[right.player].name)} <span class="pts">+${esc(q.points)}</span>`;
    else line = "Nobody got it";
    const ans = q.answer ? `<div class="plate answer-plate"><div class="in"><div class="lab">THE ANSWER</div><div class="val pop">${esc(q.answer)}</div></div></div>` : "";
    return topbar() + qplate("small") + ans + `<div class="result-line metal">${line}</div>` +
      chips({ on: new Set(right ? [right.player] : []) });
  }

  function scores(final) {
    const pl = byId();
    const ids = S.ranking || [];
    const many = ids.length > 10;
    const last = {};
    const rows = ids.map((id, i) => {
      const p = pl[id];
      const cls = i < 3 && p.score > 0 ? ` r${i + 1}` : "";
      return `<div class="row${cls}" style="${pcVars(p)}"><span class="rank">${i + 1}</span><span class="pc"></span><span class="nm">${esc(p.name)}</span><span class="score">${p.score.toLocaleString("en").replace(/,/g, " ")}</span></div>`;
    }).join("");
    const rowsN = Math.max(5, Math.ceil(ids.length / 2));
    return `<div class="sb-title metal">${final ? "FINAL SCORES" : "SCOREBOARD"}<div class="rule"></div></div>
      <div class="rows ${many ? "many" : ""}" style="grid-template-rows:repeat(${rowsN},1fr)">${rows}</div>`;
  }

  // ---------------------------------------------------------------- render
  function render() {
    if (!S) return;
    loadTheme(S.theme || "primetime");
    let html = "";
    if (S.phase === "lobby") html = lobby();
    else if (S.phase === "question" && S.mode) html = S.mode.type === "buzz" ? buzzQuestion() : choiceScreen(false);
    else if (S.phase === "reveal" && S.mode) html = S.mode.type === "buzz" ? buzzReveal() : choiceScreen(true);
    else if (S.phase === "scores") html = scores(false);
    else if (S.phase === "finished") html = scores(true);
    screen.innerHTML = '<svg width="0" height="0" style="position:absolute"><defs><linearGradient id="gw" x1="0" y1="0" x2="0" y2="1"><stop offset="0" class="shape-fill-top"/><stop offset=".5" class="shape-fill-mid"/><stop offset=".52" class="shape-fill-low"/><stop offset="1" class="shape-fill-top"/></linearGradient></defs></svg>' + html;
    renderOverlay();
    tickTimers();
  }

  function renderOverlay() {
    const r = S.radio || {};
    stage.classList.toggle("lost", !linkUp || !r.connected);
    let h = "";
    if (!linkUp) h += '<div class="banner-lost">Connection to the hub lost &mdash; reconnecting&hellip;</div>';
    else if (!r.connected) h += `<div class="banner-lost">Radio lost &mdash; reconnecting&hellip; the show goes on</div>`;
    if (S.paused) h += '<div class="paused-veil"><span class="metal">PAUSED</span></div>';
    const total = (S.players || []).length;
    const lost = (S.players || []).filter(p => !p.connected).length;
    const st = r.connected ? `<i></i>RADIO OK &nbsp;&middot;&nbsp; ${total - lost} / ${total} BUZZERS` : "<i></i>NO RADIO";
    h += `<div class="status ${r.connected ? (lost ? "warn" : "") : "bad"}">${st}</div>`;
    if (toastMsg) h += `<div class="toast">${esc(toastMsg)}</div>`;
    overlay.innerHTML = h;
  }

  // countdowns run locally between snapshots (the server sends the remaining ms when something changes)
  let lastSecs = {};
  function tickTimers() {
    if (!S || !S.mode) return;
    const elapsed = S.paused ? 0 : performance.now() - recvAt;
    document.querySelectorAll("[data-ms]").forEach(el => {
      const key = el.dataset.ms, base = S.mode[key];
      if (base == null) return;
      const ms = Math.max(0, base - elapsed);
      const secs = Math.ceil(ms / 1000);
      if (el.classList.contains("ring")) {
        const total = S.mode[el.dataset.total] || base || 1;
        const circ = parseFloat(el.dataset.circ);
        el.querySelector(".ring-fg").setAttribute("stroke-dashoffset", (circ * (1 - ms / total)).toFixed(1));
        el.querySelector(".num").textContent = secs;
        el.classList.toggle("low", secs <= 3);
      } else {
        el.textContent = secs;
      }
      if (secs !== lastSecs[key] && secs <= 3 && secs > 0 && !S.paused) play("tick");
      lastSecs[key] = secs;
    });
  }
  setInterval(tickTimers, 100);

  function sfx(a, b) {   // sounds from what changed between two snapshots
    if (!a || !b) return;
    if (b.phase === "lobby" && (b.players || []).length > (a.players || []).length) play("join");
    const ma = a.mode || {}, mb = b.mode || {};
    const same = a.question && b.question && a.question.id === b.question.id;
    if (mb.type === "buzz" && mb.state === "buzzed" && !(same && ma.state === "buzzed" && ma.winner === mb.winner)) play("buzz");
    if (same && (mb.attempts || []).length > (ma.attempts || []).length) play(mb.attempts[mb.attempts.length - 1].right ? "right" : "wrong");
    if (same && ma.state === "open" && mb.state === "closed") play("timeup");
    if (same && a.phase === "question" && b.phase === "reveal" && mb.type !== "buzz") play("reveal");
  }

  // ---------------------------------------------------------------- input
  document.addEventListener("keydown", e => {
    const c = GSB.keyToCommand(e, S);
    if (!c) return;
    e.preventDefault();
    GSB.cmd(c[0], c[1]).catch(err => {
      toastMsg = String(err);
      clearTimeout(toastTimer);
      toastTimer = setTimeout(() => { toastMsg = ""; if (S) renderOverlay(); }, 3000);
      if (S) renderOverlay();
    });
  });

  let selftestDone = false;
  GSB.connect("show", (state, at) => {
    prev = S; S = state; recvAt = at; lastSecs = {};
    sfx(prev, S);
    questionSound(prev, S);
    render();
    document.body.dataset.phase = S.phase;            // for headless checks
    // ?test=1&key=<key>: press one key once (headless check that the keyboard map reaches the server)
    if (TEST && P.get("key") && !selftestDone) {
      selftestDone = true;
      document.dispatchEvent(new KeyboardEvent("keydown", { key: P.get("key"), bubbles: true }));
    }
  }, up => { if (up !== linkUp) { linkUp = up; if (S) renderOverlay(); } });
})();
