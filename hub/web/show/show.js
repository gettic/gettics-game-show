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

  let S = null, prev = null, recvAt = 0, linkUp = true, themeName = "pixel", theme = null, toastMsg = "", toastTimer = 0;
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
  // teams: a player's color on screen is the team color (their buzzer's glow band shows it too)
  const teamOf = p => (S.teams && p && p.team != null ? S.teams[p.team] || null : null);
  const pcVars = p => { const c = (teamOf(p) || p).color; return `--pc:${esc(c)};--pc-a:${esc(c)}66`; };
  // --tc = the team color, --tink = black or white text on it (whichever reads better)
  function inkOn(hex) {
    const n = parseInt(String(hex).slice(1), 16);
    if (isNaN(n)) return "#fff";
    const lum = 0.299 * (n >> 16 & 255) + 0.587 * (n >> 8 & 255) + 0.114 * (n & 255);
    return lum > 140 ? "#111" : "#fff";
  }
  const tVars = t => `--tc:${esc(t.color)};--tink:${inkOn(t.color)}`;
  const fmtPts = n =>Number(n).toLocaleString("en").replace(/,/g, " ");
  const isBuzz = m => m && (m.type === "buzz" || m.type === "picture_reveal");    // buzz-in kinds (answer out loud)

  function topbar(extra, label) {
    const q = S.quiz;
    if (!q || q.round_index == null) return "";
    const r = q.rounds[q.round_index];
    let pts = S.question && S.question.points != null ? `<span class="sep">&middot;</span><span class="pill">${fmtPts(S.question.points)} pts</span>` : "";
    const el = S.elimination;
    if (el) pts += `<span class="sep">&middot;</span><span class="pill el">${el.saved ? "Everyone missed &middot; nobody loses a life"
      : `Elimination &middot; ${esc(el.left)} ${el.by_team ? (el.left === 1 ? "team" : "teams") : ""} left`}</span>`;
    const lt = S.lightning;
    if (lt && !label) label = `${esc(q.round_title)} &nbsp;&middot;&nbsp; Lightning bonus${lt.started ? ` &nbsp;&middot;&nbsp; Question ${Math.min(lt.count, lt.questions)} of ${esc(lt.questions)}` : ""}`;
    // speed round: the question count and the big round clock instead of "Question n of m"
    if (S.speed) {
      const clock = S.speed.over ? '<span class="spd over">TIME&rsquo;S UP</span>'
        : `<span class="spd"><b class="spdnum" data-ms="speed_left_ms"></b><small>s</small></span>`;
      return `<div class="top speed"><div class="rule"></div><span>${esc(q.round_title)} &nbsp;&middot;&nbsp; Question ${S.speed.count}</span>${clock}${pts}<div class="rule"></div></div>`;
    }
    return `<div class="top ${el ? "el" : ""}"><div class="rule"></div><span>${label || `${esc(q.round_title)} &nbsp;&middot;&nbsp; Question ${q.question_index + 1} of ${r.questions}`}</span>${extra || ""}${pts}<div class="rule"></div></div>`;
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

  // elimination: hearts on each chip, players who are out struck through; "OUT" pops on the ones just knocked out
  function hearts(n, start) {
    if (start > 5) return `<span class="hearts">&#9829;<b>${esc(n)}</b></span>`;
    return `<span class="hearts">${"&#9829;".repeat(Math.max(0, n))}<i>${"&#9829;".repeat(Math.max(0, start - n))}</i></span>`;
  }
  function chips(opt) {
    opt = opt || {};
    const ps = S.players || [];
    const el = S.elimination, lost = new Set(el && S.phase === "reveal" ? el.lost_now || [] : []);
    const one = p => {
      const cls = ["chip"];
      if (opt.on && opt.on.has(p.id)) cls.push("on");
      const lv = el ? (el.lives || {})[p.id] || 0 : null;
      if ((opt.out && opt.out.has(p.id)) || (el && lv <= 0)) cls.push("out");
      if (lost.has(p.id)) cls.push(lv <= 0 ? "justout" : "hit");
      if (!p.connected) cls.push("lost");
      let tail = "";
      const lives = el ? hearts(lv, el.start) + (lost.has(p.id) && lv <= 0 ? '<span class="outtag pop">OUT</span>' : "") : "";
      if (opt.tick && opt.tick.has(p.id)) tail = '<span class="tick">&#10003;</span>';
      if (opt.pts && opt.pts[p.id] != null && opt.pts[p.id] !== 0) {
        const v = opt.pts[p.id];
        tail = `<span class="pts ${v < 0 ? "neg" : ""}">${v > 0 ? "+" : ""}${fmtPts(v)}</span>`;
      }
      if (!p.connected) tail = '<span class="pts">&#9888; no signal</span>';
      return `<div class="${cls.join(" ")}" style="${pcVars(p)}">${esc(p.name)}${lives}${tail}</div>`;
    };
    if (!S.teams) return `<div class="chips ${ps.length > 10 ? "many" : ""}">` + ps.map(one).join("") + "</div>";
    // teams: the chips in one group per team, the team name (and its points after an A-D reveal) in front
    return `<div class="chips teams ${ps.length > 8 ? "many" : ""}">` + S.teams.map(t => {
      const v = opt.teamPts ? opt.teamPts[t.index] : null;
      const gain = v ? `<span class="pts ${v < 0 ? "neg" : ""}">${v > 0 ? "+" : ""}${fmtPts(v)}</span>` : "";
      return `<div class="tgroup" style="${tVars(t)}"><span class="tname">${esc(t.name)}${gain}</span>${ps.filter(p => p.team === t.index).map(one).join("")}</div>`;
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
    if (S.teams) return teamLobby();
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

  // the lobby in teams: one column per team; with team_pick = buttons the A-D key over each column
  function teamLobby() {
    const byP = byId(), buttons = S.team_pick === "buttons";
    const most = Math.max(1, ...S.teams.map(t => t.members.length));
    const cols = S.teams.map(t => {
      const members = t.members.map(id => byP[id]).filter(Boolean).map(p =>
        `<div class="tslot ${S.v && !TEST ? "pop" : ""}"><span class="nm">${esc(p.name)}</span>${p.named ? "" : '<span class="new">NEW</span>'}</div>`).join("");
      return `<div class="tcol" style="${tVars(t)}"><div class="thead">${buttons ? `<span class="tkey">${"ABCD"[t.index]}</span>` : ""}<span class="tn">${esc(t.name)}</span></div>
        ${members || '<div class="tslot empty"><span class="nm">waiting&hellip;</span></div>'}</div>`;
    }).join("");
    const fixed = S.join_mode === "fixed_numbers";
    const join = !S.quiz ? "Load a quiz on the host page" : fixed ? "Buzzers ready" : 'Press your buzzer to <span class="metal">join</span>!';
    const how = buttons ? "Pick your team with the A-D buttons" : "The host puts you in a team";
    return `<div class="lobby-title small"><div class="brand-small metal">GETTIC'S</div><div class="brand-big metal">GAME SHOW</div>
      <div class="rule"></div><div class="quiz">${S.quiz ? esc(S.quiz.title) : ""}</div></div>
      <div class="join-hint teams">${join} <span class="sub">${how}</span></div>
      <div class="tcols n${S.teams.length} ${most > 5 ? "many" : ""}">${cols}</div>
      ${S.host_url ? `<div class="host-hint">Host page: <b>${esc(S.host_url)}</b></div>` : ""}`;
  }

  // ---------------------------------------------------------------- picture reveal
  // The picture is drawn into a small canvas (a few dozen pixels across) and scaled up with
  // image-rendering: pixelated: cheap on a Pi 3 (no blur filters). "tiles" covers tiles and uncovers them by step.
  function rvPlate(cls) {
    const q = S.question, r = S.mode.reveal || {};
    if (!q.picture) return `<div class="plate rv-plate ${cls || ""}"><div class="in"></div></div>`;    // editor preview before a picture is added
    return `<div class="plate rv-plate ${cls || ""}"><div class="in"><canvas class="rv-canvas" data-src="${esc(mediaUrl(q.picture))}"
      data-step="${esc(r.step)}" data-steps="${esc(r.steps)}" data-style="${esc(r.style)}" data-seed="${esc(q.id)}"></canvas></div></div>`;
  }

  function revealQuestion() {
    const m = S.mode, r = m.reveal || {}, q = S.question;
    const out = new Set(m.locked_out || []);
    let mid = "";
    if (m.state === "waiting") mid = '<div class="wait-pill">GET READY</div>';
    else if (m.open) mid = m.steal ? '<div class="open-pill">BUZZ IN TO STEAL!</div>' : '<div class="open-pill">BUZZ IN!</div>';
    // labels: the most points at the left, the least at the right; the marker starts left and moves right,
    // the bar is the part still to win (from the marker to the right end), so it drains as the picture clears
    const span = Math.max(1, (r.points_max || 0) - (r.points_min || 0));
    const pct = Math.max(0, Math.min(100, ((r.points_max - r.points_now) / span) * 100));
    const info = `<div class="rv-info"><b>Step ${esc(r.step)} of ${esc(r.steps)}</b> &middot; ${r.running || m.state === "waiting" ? `clearer every ${esc(r.step_s)} s` : "the picture has stopped"} &middot; buzz early for more points</div>`;
    const bar = `<div class="rv-bar"><i style="margin-left:${pct.toFixed(1)}%;width:${(100 - pct).toFixed(1)}%"></i></div>
      <div class="rv-nums">${pct > 9 ? `<span style="left:0">${fmtPts(r.points_max)}</span>` : ""}<span class="now" style="left:${pct.toFixed(1)}%">${fmtPts(r.points_now)}</span>${pct < 91 ? `<span style="left:100%">${fmtPts(r.points_min)}</span>` : ""}</div>`;
    const tl = m.time_left_ms != null && m.open ? `<div class="timeleft rv-tl"><span data-ms="time_left_ms" class="secs"></span> s left</div>` : "";
    const txt = q.text ? `<div class="rv-q">${esc(q.text)}</div>` : "";
    return `<div class="rv">${topbar()}${rvPlate(q.text ? "" : "notext")}${txt}${info}${bar}${mid}${tl}</div>` + chips({ out });
  }

  function revealResult() {
    const q = S.question;
    const ans = q.answer ? `<div class="rv-answer"><span class="lab">THE ANSWER</span><span class="val pop">${esc(q.answer)}</span></div>` : "";
    const pic = q.picture ? `<img alt="" src="${esc(mediaUrl(q.picture))}">` : "";
    return `<div class="rv">${topbar()}<div class="plate rv-plate sharp"><div class="in">${pic}</div></div>${ans}` +
      `<div class="result-line metal">${resultLine()}</div></div>` + chips({ on: new Set(rightAttempt() ? [rightAttempt().player] : []) });
  }

  const imgs = {};
  function withImage(src, cb) {
    let im = imgs[src];
    if (!im) { im = imgs[src] = new Image(); im.src = src; }
    if (im.complete && im.naturalWidth) cb(im);
    else im.addEventListener("load", () => cb(im), { once: true });
  }
  // smaller copies of the picture, each half the size of the one before (so a block is an average, not one sample)
  function halves(im, w, h, cols) {
    im._halves = im._halves || [];
    let src = im, sw = w, sh = h, i = 0;
    while (sw / 2 >= cols * 2) {
      let c = im._halves[i];
      if (!c) {
        c = document.createElement("canvas");
        c.width = Math.max(1, Math.round(sw / 2)); c.height = Math.max(1, Math.round(sh / 2));
        c.getContext("2d").drawImage(src, 0, 0, c.width, c.height);
        im._halves[i] = c;
      }
      src = c; sw = c.width; sh = c.height; i++;
    }
    return src;
  }
  function seeded(text) {
    let a = 0;
    for (const ch of String(text)) a = (a * 31 + ch.charCodeAt(0)) >>> 0;
    return () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  }
  function drawReveal(cv, im) {
    if (!cv.isConnected) return;
    const iw = im.naturalWidth || 400, ih = im.naturalHeight || 300;
    const box = cv.parentElement, pad = 2 * 18;
    const k = Math.min((box.clientWidth - pad) / iw, (box.clientHeight - pad) / ih);
    const dw = Math.max(1, Math.round(iw * k)), dh = Math.max(1, Math.round(ih * k));
    cv.style.width = dw + "px"; cv.style.height = dh + "px";
    const step = +cv.dataset.step || 1, steps = +cv.dataset.steps || 1, t = steps > 1 ? (step - 1) / (steps - 1) : 1;
    const ctx = cv.getContext("2d");
    if (cv.dataset.style === "tiles") {
      cv.width = dw; cv.height = dh;
      ctx.drawImage(im, 0, 0, dw, dh);
      const C = 8, R = 5, order = [...Array(C * R).keys()], rnd = seeded(cv.dataset.seed);
      for (let i = order.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [order[i], order[j]] = [order[j], order[i]]; }
      const open = Math.min(order.length, Math.ceil(order.length * step / (steps + 1)));
      ctx.fillStyle = getComputedStyle(cv).getPropertyValue("--rv-cover").trim() || "#141c36";
      ctx.strokeStyle = "rgba(255,255,255,.18)"; ctx.lineWidth = 2;
      for (const n of order.slice(open)) {
        const x = Math.round((n % C) * dw / C), y = Math.round(Math.floor(n / C) * dh / R);
        const x2 = Math.round(((n % C) + 1) * dw / C), y2 = Math.round((Math.floor(n / C) + 1) * dh / R);
        ctx.fillRect(x, y, x2 - x, y2 - y); ctx.strokeRect(x + 1, y + 1, x2 - x - 2, y2 - y - 2);
      }
      cv.classList.remove("px");
    } else {
      const cols = Math.max(4, Math.round(6 * Math.pow(16, t)));          // 6 blocks across at step 1, 96 at the last
      const rows = Math.max(3, Math.round(cols * ih / iw));
      cv.width = cols; cv.height = rows;
      ctx.imageSmoothingEnabled = true;
      ctx.drawImage(halves(im, iw, ih, cols), 0, 0, cols, rows);
      cv.classList.add("px");
    }
  }
  function drawReveals() {
    const cvs = [...document.querySelectorAll("canvas.rv-canvas")], shown = new Set(cvs.map(cv => cv.dataset.src));
    for (const src of Object.keys(imgs)) if (!shown.has(src)) delete imgs[src];     // free old pictures and their copies
    cvs.forEach(cv => withImage(cv.dataset.src, im => drawReveal(cv, im)));
  }

  function buzzQuestion() {
    const m = S.mode;
    const out = new Set(m.locked_out || []);
    if (m.state === "buzzed") return buzzed();
    if (m.type === "picture_reveal") return revealQuestion();
    let mid = "";
    if (m.state === "waiting") mid = '<div class="wait-pill">GET READY</div>';
    else if (m.open) mid = m.steal ? '<div class="open-pill">BUZZ IN TO STEAL!</div>' : '<div class="open-pill">BUZZ IN!</div>';
    const tl = m.time_left_ms != null && m.open ? `<div class="timeleft"><span data-ms="time_left_ms" class="secs"></span> s left</div>` : "";
    return topbar() + qplate("tall") + mid + tl + chips({ out });
  }

  function buzzed() {
    if (S.lightning) return lightningBuzzed();
    const m = S.mode, pl = byId(), w = pl[m.winner];
    if (!w) return topbar() + (m.type === "picture_reveal" ? rvPlate("") : qplate("tall"));
    const q = (m.queue || []).slice(0, 3).map(x => !pl[x.player] ? "" : x.late ? `<b>${esc(pl[x.player].name)}</b>`
      : `<b>${esc(pl[x.player].name)}</b> +${(x.gap_ms / 1000).toFixed(2)} s`).filter(Boolean);
    const next = q.length ? `<div class="nextline">Next in line &nbsp; ${q.join(" &nbsp;&middot;&nbsp; ")}</div>` : "";
    const timer = m.countdown_ms != null ? ring("big", "countdown_ms", "countdown_total_ms") :
      (m.time_up ? '<div class="ring big"><div class="num done">TIME</div></div>' : "");
    const team = teamOf(w);
    return `<div class="playerlight" style="${pcVars(w)}"></div>` + topbar() + (m.type === "picture_reveal" ? rvPlate("small") : qplate("small")) +
      `<div class="band" style="${pcVars(w)}"></div><div class="bname silver pop ${nameClass(w.name)}">${esc(w.name)}</div>
       <div class="btag metal">${team ? `<span class="tcolor" style="${tVars(team)}">${esc(team.name)}</span> &middot; ` : ""}${m.steal && m.steal.on ? `Steal chance &middot; ${fmtPts(m.steal.points)} points` : "Buzzed in first"}</div>` + timer + next + chips({ on: new Set([w.id]), out: new Set(m.locked_out || []) });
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
    const near = new Set(revealed && q.type === "number" ? m.near || [] : []);
    const answers = choiceButtons().map(([b, text]) => {
      const cls = ["ans", b.toLowerCase()];
      let tail = "";
      if (revealed) {
        cls.push(b === correct ? "right" : near.has(b) ? "near" : "dim");
        if (split && !S.lightning) tail += `<span class="count">${split[b] || 0}</span>`;
        if (b === correct) tail += '<span class="mark">&#10003;</span>';
        else if (near.has(b)) tail += '<span class="mark near">&#8776;</span>';
      }
      return `<div class="${cls.join(" ")}"><div class="in"><span class="key">${esc(b)}</span>${shapeSvg(b)}<span class="t ${text.length > 24 ? "long" : ""}">${esc(text)}</span>${tail}</div></div>`;
    }).join("");
    const answered = new Set(m.answered || []);
    const left = revealed ? "" : (m.state === "open" ? ring("side", "time_left_ms", "time_total_ms") : '<div class="ring side"><div class="num done">TIME</div></div>');
    let count = `<div class="answered"><div class="big">${m.answered_count}<em>/${m.players_total}</em></div><div class="lab">ANSWERED</div></div>`;
    let hint = "";
    if (revealed && q.type === "number" && q.answer != null) {
      const a = String(q.answer);
      count = `<div class="plate numbox"><div class="in"><div class="lab">THE ANSWER</div><div class="val pop ${a.length > 7 ? "xlong" : a.length > 4 ? "long" : ""}">${esc(a)}</div></div></div>`;
      const share = m.near_pct === 50 ? "half the points" : `${esc(m.near_pct)} % of the points`;
      hint = `<div class="num-hint"><b>${esc(correct)}</b> is right` + (near.size ? ` &middot; <b>${[...near].map(esc).join("</b> and <b>")}</b> ${near.size > 1 ? "are" : "is"} next to it: ${share}` : "") + "</div>";
    }
    if (m.wager && q.type !== "number") {
      hint = revealed ? '<div class="num-hint">Right: <b>+ the bet</b> &middot; Wrong or no answer: <b>&minus; the bet</b></div>'
        : `<div class="num-hint">${m.wager.by_team ? "One answer per team" : "Everyone answers"} &middot; the bets are on the line</div>`;
    }
    if (S.lightning) {          // the pot instead of the answer count, the player and the ladder instead of the chips
      const line = revealed ? `<div class="lt-result metal">${ltLine()}</div>` : "";
      return topbar() + left + qplate() + ltPot() + `<div class="answers ${q.type === "truefalse" ? "two" : ""}">${answers}</div>` + line + ltStrip();
    }
    const pts = {};
    if (revealed && m.results) for (const [pid, r] of Object.entries(m.results)) pts[pid] = r.points;
    const teamPts = revealed && m.team_results ? m.team_results : null;
    return topbar() + left + qplate() + count +
      `<div class="answers ${q.type === "truefalse" ? "two" : ""}">${answers}</div>` + hint +
      chips(revealed ? { pts, teamPts, on: new Set(Object.keys(pts).map(Number).filter(k => pts[k] > 0)) } : { tick: answered });
  }

  // final wager: the bet screen (category, A-D = how much of the points), bets secret until the reveal (mock-up 3)
  function wagerBets() {
    const m = S.mode, w = m.wager, betting = w.phase === "betting";
    const answers = w.steps.map((p, i) => {
      const b = "ABCD"[i];
      return `<div class="ans ${b.toLowerCase()}"><div class="in"><span class="key">${b}</span>${shapeSvg(b)}<span class="t">${p >= 100 ? "ALL IN" : esc(p) + " %"}</span></div></div>`;
    }).join("");
    const left = betting ? ring("side", "time_left_ms", "time_total_ms") : '<div class="ring side"><div class="num done">&#10003;</div></div>';
    const whose = w.by_team ? "your team's score" : "your score";
    const plate = `<div class="plate qplate"><div class="in"><span class="qtext wcat ${w.category.length > 30 ? "long" : ""}"><span>Category: <b>${esc(w.category)}</b></span><small>How much of ${whose} do you bet?</small></span></div></div>`;
    const count = `<div class="answered"><div class="big">${w.bet_count}<em>/${w.bet_total}</em></div><div class="lab">BET</div></div>`;
    const note = `<div class="betnote">${betting ? "Bets stay secret until the answer is revealed" : "All bets are in &middot; here comes the question"}</div>`;
    const did = new Set(w.betted || []);
    const tick = new Set((S.players || []).filter(p => (w.by_team ? did.has(p.team) : did.has(p.id))).map(p => p.id));
    const label = `${esc(S.quiz.round_title)} &nbsp;&middot;&nbsp; Place your bet`;
    return topbar("", label) + left + plate + count + `<div class="answers ${w.steps.length === 2 ? "two" : ""}">${answers}</div>` + note + chips({ tick });
  }

  // ---------------------------------------------------------------- lightning bonus
  // One player (or team) plays alone: the name big, the pot, and the ladder of what each right answer is worth.
  function ltWho() {
    const lt = S.lightning, pl = byId();
    if (lt.team != null && S.teams && S.teams[lt.team]) {
      const t = S.teams[lt.team];
      return { name: t.name, color: t.color, members: t.members.map(id => pl[id]).filter(Boolean) };
    }
    const p = pl[lt.player];
    return p ? { name: p.name, color: (teamOf(p) || p).color } : null;
  }
  function ltLadder() {
    const lt = S.lightning, all = lt.ladder || [];
    const from = all.length > 8 ? Math.max(0, Math.min(all.length - 8, lt.right - 3)) : 0;   // at most 8 steps on screen
    return '<div class="lt-ladder">' + all.slice(from, from + 8).map((v, k) => {
      const i = from + k;
      let cls = i < lt.right ? "won" : i === lt.right && !lt.over ? "next" : "";
      if (lt.over && lt.result === "lost" && i < lt.right) cls = "lost";
      return `<span class="${cls}">${fmtPts(v)}</span>`;
    }).join("") + "</div>";
  }
  function ltStrip() {
    const w = ltWho();
    return `<div class="lt-strip" style="--pc:${esc(w ? w.color : "#888")}"><span class="lt-nm">${w ? esc(w.name) : "?"}</span>${ltLadder()}</div>`;
  }
  function ltPot() {
    const lt = S.lightning, v = fmtPts(lt.pot);
    const sub = lt.over ? (lt.awarded ? "WON" : "LOST") : `next: ${fmtPts(lt.next_pot)}`;
    return `<div class="plate numbox ltpot"><div class="in"><div class="lab">POT</div><div class="val ${v.length > 7 ? "xlong" : v.length > 4 ? "long" : ""}">${v}</div><div class="nx">${sub}</div></div></div>`;
  }
  function ltLine() {
    const lt = S.lightning, w = ltWho(), who = w ? esc(w.name) : "";
    if (S.mode.skipped) return "Question skipped";
    if (lt.result === "won") return `${who} wins the bonus <span class="pts">+${fmtPts(lt.awarded)}</span>`;
    if (lt.result === "kept") return `Wrong &middot; ${who} keeps <span class="pts">+${fmtPts(lt.awarded)}</span>`;
    if (lt.result === "lost") return lt.pot ? `Wrong &middot; the pot of ${fmtPts(lt.pot)} is lost` : "Wrong &middot; the bonus is over";
    return `Right! The pot is now <span class="pts">${fmtPts(lt.pot)}</span>`;
  }
  function lightningIntro() {
    const lt = S.lightning, w = ltWho(), team = !!S.teams;
    const wrong = lt.wrong === "keep_pot" ? "a wrong answer ends it (the pot is kept)" : "a wrong answer ends it, and the pot is lost";
    const name = w ? `<div class="lt-big pop ${nameClass(w.name)}" style="--pc:${esc(w.color)}">${esc(w.name)}</div>${w.members ? `<div class="lt-members">${w.members.map(p => esc(p.name)).join(" &middot; ")}</div>` : ""}`
      : `<div class="lt-big who">WHO PLAYS?</div><div class="lt-members">The host picks the ${team ? "team" : "player"}</div>`;
    return topbar() + `<div class="lt-title metal">LIGHTNING BONUS</div>${name}
      <div class="lt-rules">${esc(lt.questions)} questions &middot; ${esc(lt.time_s)} seconds each &middot; every right answer doubles the pot &middot; ${wrong}</div>
      <div class="lt-strip intro">${ltLadder()}</div>`;
  }
  function lightningBuzzed() {
    const m = S.mode, lt = S.lightning, w = ltWho() || { name: "?", color: "#888" };
    const timer = m.countdown_ms != null ? ring("big", "countdown_ms", "countdown_total_ms") :
      (m.time_up ? '<div class="ring big"><div class="num done">TIME</div></div>' : "");
    const pc = `--pc:${esc(w.color)};--pc-a:${esc(w.color)}66`;
    return `<div class="playerlight" style="${pc}"></div>` + topbar() + qplate("small") +
      `<div class="band" style="${pc}"></div><div class="bname silver pop ${nameClass(w.name)}">${esc(w.name)}</div>
       <div class="btag metal">Answer out loud &middot; pot ${fmtPts(lt.pot)} &rarr; ${fmtPts(lt.next_pot)}</div>` + timer + `<div class="lt-strip intro low">${ltLadder()}</div>`;
  }

  // ---------------------------------------------------------------- elimination: the winner screen
  function standing() {
    const el = S.elimination, pl = byId();
    let title = "NOBODY LEFT", name = "", color = "#ffffff";
    const last = el.left <= 1;
    if (el.by_team && S.teams && el.win_teams.length) {
      title = last && el.win_teams.length === 1 ? "LAST TEAM STANDING" : "MOST LIVES LEFT";
      name = el.win_teams.map(i => S.teams[i].name).join(" & ");
      color = S.teams[el.win_teams[0]].color;
    } else if (el.winners.length) {
      title = last && el.winners.length === 1 ? "LAST ONE STANDING" : "MOST LIVES LEFT";
      name = el.winners.map(id => (pl[id] ? pl[id].name : "")).join(" & ");
      const p = pl[el.winners[0]];
      color = p ? (teamOf(p) || p).color : color;
    }
    const sub = el.points && name ? `<div class="el-sub">${el.winners.length > 1 && !el.by_team ? "each " : ""}<span class="pts">+${fmtPts(el.points)}</span></div>` : "";
    return `<div class="sb-title metal">${title}<div class="rule"></div></div>
      <div class="el-win pop ${name.length > 16 ? "xlong" : name.length > 9 ? "long" : ""}" style="--pc:${esc(color)}">${esc(name)}</div>${sub}` + chips();
  }

  // scoreboard: what the next round is when it is a special kind
  function nextRound() {
    const n = S.next_round;
    if (!n) return "";
    let what = n.kind === "speed" ? `Speed round &middot; ${esc(n.seconds)} seconds on the clock` : "Final wager &middot; bet your points";
    if (n.kind === "elimination") what = `Elimination &middot; ${esc(n.lives)} ${n.lives === 1 ? "life" : "lives"} each &middot; last one standing wins`;
    if (n.kind === "lightning") {
      const pl = byId(), t = n.team != null && S.teams ? S.teams[n.team] : null, p = pl[n.player];
      what = `Lightning bonus &middot; ${t ? `<b>${esc(t.name)}</b> plays` : p ? `<b>${esc(p.name)}</b> plays` : "one player plays alone"}`;
    }
    return `<div class="sb-next">Up next: <b>${esc(n.title)}</b> &middot; ${what}</div>`;
  }

  const rightAttempt = () => (S.mode.attempts || []).find(a => a.right);
  function resultLine() {
    const m = S.mode, q = S.question, pl = byId(), right = rightAttempt();
    if (m.skipped) return "Question skipped";
    const who = p => { const t = teamOf(p); return t ? `<span class="tcolor" style="${tVars(t)}">${esc(t.name)}</span> &middot; ${esc(p.name)}` : esc(p.name); };
    if (right && pl[right.player] && right.steal && m.steal) return `${who(pl[right.player])} steals <span class="pts">+${fmtPts(m.steal.points)}</span>`;
    if (right && pl[right.player]) return `${who(pl[right.player])} <span class="pts">+${fmtPts(q.points)}</span>`;
    return "Nobody got it";
  }

  function buzzReveal() {
    const q = S.question, right = rightAttempt();
    if (S.mode.type === "picture_reveal") return revealResult();
    const ans = q.answer ? `<div class="plate answer-plate"><div class="in"><div class="lab">THE ANSWER</div><div class="val pop">${esc(q.answer)}</div></div></div>` : "";
    if (S.lightning) return topbar() + qplate("small") + ans + `<div class="result-line metal">${ltLine()}</div>` + ltStrip();
    return topbar() + qplate("small") + ans + `<div class="result-line metal">${resultLine()}</div>` +
      chips({ on: new Set(right ? [right.player] : []) });
  }

  // teams: one row per team, its members under the name (mock-up 1)
  function teamScores(final) {
    const pl = byId(), byT = Object.fromEntries(S.teams.map(t => [t.index, t]));
    const rows = (S.team_ranking || []).map((ti, i) => {
      const t = byT[ti], names = t.members.map(id => pl[id] ? esc(pl[id].name) : "").filter(Boolean).join(" &middot; ");
      const cls = i < 3 && t.score > 0 ? ` r${i + 1}` : "";
      return `<div class="row team${cls}" style="--pc:${esc(t.color)};--pc-a:${esc(t.color)}66"><span class="rank">${i + 1}</span><span class="pc"></span><span class="nm">${esc(t.name)}<small>${names || "&nbsp;"}</small></span><span class="score">${fmtPts(t.score)}</span></div>`;
    }).join("");
    return `<div class="sb-title metal">${final ? "FINAL SCORES" : "TEAM SCORES"}<div class="rule"></div></div>
      <div class="rows teams n${S.teams.length}">${rows}</div>${final ? "" : nextRound()}`;
  }

  function scores(final) {
    if (S.teams) return teamScores(final);
    const pl = byId();
    const ids = S.ranking || [];
    const many = ids.length > 10;
    const rows = ids.map((id, i) => {
      const p = pl[id];
      const cls = i < 3 && p.score > 0 ? ` r${i + 1}` : "";
      return `<div class="row${cls}" style="${pcVars(p)}"><span class="rank">${i + 1}</span><span class="pc"></span><span class="nm">${esc(p.name)}</span><span class="score">${p.score.toLocaleString("en").replace(/,/g, " ")}</span></div>`;
    }).join("");
    const rowsN = Math.max(5, Math.ceil(ids.length / 2));
    return `<div class="sb-title metal">${final ? "FINAL SCORES" : "SCOREBOARD"}<div class="rule"></div></div>
      <div class="rows ${many ? "many" : ""}" style="grid-template-rows:repeat(${rowsN},1fr)">${rows}</div>${final ? "" : nextRound()}`;
  }

  // ---------------------------------------------------------------- render
  let lastHtml = null, lastOverlay = null;   // the DOM is only replaced when the screen really changes
  function render() {
    if (!S) return;
    loadTheme(S.theme || "pixel");
    let html = "";
    if (S.phase === "lobby") html = lobby();
    else if (S.phase === "question" && S.mode && S.mode.wager && S.mode.wager.phase !== "question") html = wagerBets();
    else if (S.phase === "question" && S.mode && S.lightning && S.mode.state === "intro") html = lightningIntro();
    else if (S.phase === "question" && S.mode) html = isBuzz(S.mode) ? buzzQuestion() : choiceScreen(false);
    else if (S.phase === "reveal" && S.mode) html = isBuzz(S.mode) ? buzzReveal() : choiceScreen(true);
    else if (S.phase === "scores" && S.elimination && S.elimination.over) html = standing();
    else if (S.phase === "scores") html = scores(false);
    else if (S.phase === "finished") html = scores(true);
    if (html !== lastHtml) {   // snapshots that change nothing on screen (e.g. battery status) keep the DOM,
      lastHtml = html;         // so the pop animations only play on real events
      screen.innerHTML = '<svg width="0" height="0" style="position:absolute"><defs><linearGradient id="gw" x1="0" y1="0" x2="0" y2="1"><stop offset="0" class="shape-fill-top"/><stop offset=".5" class="shape-fill-mid"/><stop offset=".52" class="shape-fill-low"/><stop offset="1" class="shape-fill-top"/></linearGradient></defs></svg>' + html;
      drawReveals();
      fitScreen();
    }
    renderOverlay();
    tickTimers();
  }

  // ---------------------------------------------------------------- fitting text (every theme has its own fonts and sizes)
  // Runs once per new screen and again when the theme's CSS or fonts finish loading. Measures layout sizes only
  // (not affected by the stage scaling), a few steps per element: light enough for a Pi 3.
  function shrinkUntil(el, fits, min) {
    let fs = parseFloat(getComputedStyle(el).fontSize);
    for (let i = 0; i < 30 && !fits() && fs > min; i++) { fs = Math.max(min, Math.floor(fs * 0.92)); el.style.fontSize = fs + "px"; }
  }
  function fitScreen() {
    // the buzzed name: as big as fits next to the countdown ring, kept centered in the band
    screen.querySelectorAll(".bname").forEach(el => {
      el.style.fontSize = ""; el.style.top = "";
      if (el.scrollWidth <= el.clientWidth + 1) return;
      const top0 = el.offsetTop, h0 = el.offsetHeight;
      shrinkUntil(el, () => el.scrollWidth <= el.clientWidth + 1, 60);
      el.style.top = Math.round(top0 + (h0 - el.offsetHeight) / 2) + "px";
    });
    // the closest-number answer (and the lightning pot): inside its box, clear of the box's corners
    screen.querySelectorAll(".numbox .val").forEach(el => {
      el.style.fontSize = "";
      const box = el.parentElement, cs = getComputedStyle(box);
      const room = (box.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight)) * 0.86;
      shrinkUntil(el, () => el.scrollWidth <= room, 20);
    });
    // team chips: when the groups wrap to a second row, try the compact size first (so they cover less)
    screen.querySelectorAll(".chips.teams").forEach(ch => {
      if (ch.dataset.compact) { ch.classList.remove("many"); delete ch.dataset.compact; }
      const gs = ch.querySelectorAll(".tgroup");
      const bottom = g => g.offsetTop + g.offsetHeight;
      const wrapped = () => gs.length > 1 && bottom(gs[gs.length - 1]) > bottom(gs[0]) + 4;
      if (!ch.classList.contains("many") && wrapped()) { ch.classList.add("many"); ch.dataset.compact = "1"; }
    });
    placeHint();
  }
  // the line under the answers stays visible: when the chips need two rows (teams), it moves up above them,
  // and the answers get a little lower so there is room
  function placeHint() {
    const hint = screen.querySelector(".num-hint, .betnote"), ch = screen.querySelector(".chips"), ans = screen.querySelector(".answers");
    if (!hint || !ch) return;
    hint.style.top = "";
    if (ans) ans.classList.remove("tight");
    const free = () => ch.offsetTop - 10;
    if (hint.offsetTop + hint.offsetHeight <= free()) return;
    if (ans) ans.classList.add("tight");
    const floor = ans ? ans.offsetTop + ans.offsetHeight + 8 : 0;
    hint.style.top = Math.max(floor, free() - hint.offsetHeight) + "px";
  }
  document.getElementById("theme-css").addEventListener("load", () => { if (S) fitScreen(); });
  if (document.fonts) {
    document.fonts.addEventListener("loadingdone", () => { if (S) fitScreen(); });
    document.fonts.ready.then(() => { if (S) fitScreen(); });
  }

  function renderOverlay() {
    const r = S.radio || {};
    stage.classList.toggle("lost", !linkUp || !r.connected);
    let h = "";
    if (!linkUp) h += '<div class="banner-lost">Connection to the hub lost &mdash; reconnecting&hellip;</div>';
    else if (!r.connected) h += `<div class="banner-lost">Buzzers reconnecting&hellip; the show goes on</div>`;
    if (S.paused) h += '<div class="paused-veil"><span class="metal">PAUSED</span></div>';
    const total = (S.players || []).length;
    const lost = (S.players || []).filter(p => !p.connected).length;
    const st = r.connected ? `<i></i>RADIO OK &nbsp;&middot;&nbsp; ${total - lost} / ${total} BUZZERS` : "<i></i>NO RADIO";
    h += `<div class="status ${r.connected ? (lost ? "warn" : "") : "bad"}">${st}</div>`;
    if (toastMsg) h += `<div class="toast">${esc(toastMsg)}</div>`;
    if (h !== lastOverlay) { lastOverlay = h; overlay.innerHTML = h; }
  }

  // countdowns run locally between snapshots (the server sends the remaining ms when something changes)
  let lastSecs = {};
  const setText = (el, v) => { v = String(v); if (el.textContent !== v) el.textContent = v; };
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
        const fg = el.querySelector(".ring-fg"), off = (circ * (1 - ms / total)).toFixed(1);
        if (fg.getAttribute("stroke-dashoffset") !== off) fg.setAttribute("stroke-dashoffset", off);
        setText(el.querySelector(".num"), secs);
        el.classList.toggle("low", secs <= 3);
      } else {
        setText(el, secs);
        if (el.classList.contains("spdnum")) el.parentElement.classList.toggle("low", secs <= 10);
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
    if (isBuzz(mb) && mb.state === "buzzed" && !(same && ma.state === "buzzed" && ma.winner === mb.winner)) play("buzz");
    if (same && (mb.attempts || []).length > (ma.attempts || []).length) play(mb.attempts[mb.attempts.length - 1].right ? "right" : "wrong");
    if (same && ma.state === "open" && mb.state === "closed") play("timeup");
    if (same && a.phase === "question" && b.phase === "reveal" && !isBuzz(mb)) play("reveal");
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
