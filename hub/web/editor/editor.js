/* Quiz editor. Runs from the hub (saves through the quiz API, autosave) or opened from a folder on a PC
   (file://: works in memory, saves by downloading a .zip). Same code, it checks which.
   The live preview is the real show page (../show/?preview=1) fed with made-up snapshots.
   Test options (headless checks only, ?test=1): open=<quiz id>, tpl=<template id>, sel=<round>,<question> | settings,
   stage=answer, csv=<url>, view=home|edit|ai (aitopic=, aipaste=), act=<action>;<action>... (click:<css> / fill:<css>=<text>). */
"use strict";

(() => {
  const D = window.GSB_EDITOR_DATA;
  const P = new URLSearchParams(location.search);
  const TEST = P.get("test") === "1";
  const OFFLINE = location.protocol === "file:";
  const LETTERS = ["A", "B", "C", "D"];
  const SET = Object.fromEntries(D.settings.map(s => [s.key, s]));
  const DEMO = ["Alex", "Sam", "Kim", "Robin", "Charlie", "Jo"];
  const app = document.getElementById("app");
  if (TEST) {          // headless checks look for this
    addEventListener("error", e => { document.body.dataset.jsError = e.message; });
    addEventListener("unhandledrejection", e => { document.body.dataset.jsError = String(e.reason && e.reason.message || e.reason); });
  }

  const st = {
    view: "home", quizzes: [], loggedIn: OFFLINE, loginErr: "",
    quizId: null, quiz: null, media: {}, serverMedia: [], sel: null, stage: "question",
    dirty: false, saving: false, saveErr: "", serverErrors: [], serverWarnings: [], csv: null, armed: null, toast: "",
    // the optional "Make a quiz with AI" view
    ai: { topic: "", count: 20, rounds: 2, types: ["buzz", "choice", "truefalse"], specials: [], level: "adults", language: "English",
      paste: "", info: null, busy: false, err: "" },
  };
  let saveTimer = 0, armTimer = 0, toastTimer = 0, previewReady = false, previewTimer = 0;

  // ---------------------------------------------------------------- small helpers
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const clone = o => JSON.parse(JSON.stringify(o));
  const $ = sel => app.querySelector(sel);
  const quizEff = key => (st.quiz && st.quiz.settings && key in st.quiz.settings ? st.quiz.settings[key] : SET[key].default);
  // eff(key, ri): the rule in force, with round ri's own rules on top when ri is given
  const ownRules = ri => (ri != null && st.quiz && st.quiz.rounds[ri] && st.quiz.rounds[ri].settings) || null;
  const eff = (key, ri) => { const o = ownRules(ri); return o && key in o && !SET[key].quiz_only ? o[key] : quizEff(key); };
  // play(key, ri): the rule a question plays with; a speed round's own rules win (same as settings.apply_round_kind)
  const play = (key, ri) => {
    if (ri == null || eff("round_kind", ri) !== "speed") return eff(key, ri);
    const secs = eff("speed_question_s", ri), pts = eff("speed_points", ri);
    const over = { choice_time_s: secs, truefalse_time_s: secs, choice_points: "fixed", choice_fixed_points: pts, number_points: "fixed",
      buzz_points: pts, buzz_opens: "on_show", choice_reveal: "auto", buzz_time_limit_s: eff("speed_skip_unanswered", ri) ? secs : 0 };
    return key in over ? over[key] : eff(key, ri);
  };
  const takesBets = q => ["choice", "truefalse", "number"].includes(q.type);
  const isWager = (q, ri) => ri != null && eff("round_kind", ri) === "wager" && takesBets(q);
  // lightning bonus: one player plays the round's questions for a pot (a picture reveal plays as usual)
  const isLightning = (q, ri) => ri != null && eff("round_kind", ri) === "lightning" && q.type !== "picture_reveal";
  const isElim = ri => ri != null && eff("round_kind", ri) === "elimination";
  const answerColors = () => ((D.themes[eff("theme")] || D.themes.pixel || {}).answers || {});
  const kindOf = q => (q.type === "truefalse" ? "truefalse" : (q.kind === "media" ? "media" : q.type));
  const allQuestions = () => (st.quiz ? st.quiz.rounds.flatMap((r, ri) => r.questions.map((q, qi) => ({ q, ri, qi }))) : []);

  function toast(msg, ok) {
    st.toast = { msg: String(msg), ok: !!ok };
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { st.toast = ""; drawToast(); }, 4000);
    drawToast();
  }
  function drawToast() {
    let t = document.getElementById("toast");
    if (!st.toast) { if (t) t.remove(); return; }
    if (!t) { t = document.createElement("div"); t.id = "toast"; document.body.appendChild(t); }
    t.className = "toast" + (st.toast.ok ? " ok" : "");
    t.textContent = st.toast.msg;
  }

  function newId() {
    const used = new Set(allQuestions().map(x => x.q.id));
    let i = used.size + 1, id;
    do { id = "q" + i++; } while (used.has(id));
    return id;
  }
  function newQuestion(type) {
    const q = { id: newId(), type, text: "", picture: null, sound: null, notes: "", points: null, time: null };
    if (type === "buzz") q.answer = "";
    if (type === "choice") { q.options = ["", "", "", ""]; q.correct = "A"; }
    if (type === "truefalse") q.correct = true;
    if (type === "number") { q.answer = null; q.ranges = []; }
    if (type === "picture_reveal") q.answer = "";
    return q;
  }

  // ---------------------------------------------------------------- teams (same as settings.team_list in the hub)
  // teamList(n): n teams' names and colors from team_names / team_colors; a missing or bad one -> the standard one
  function teamList(n) {
    const dn = SET.team_names.default.split(","), dc = SET.team_colors.default.split(",");
    const names = String(quizEff("team_names") || "").split(",").map(x => x.trim().replace(/\s+/g, " ").slice(0, 24));
    const cols = String(quizEff("team_colors") || "").split(",").map(x => x.trim());
    return Array.from({ length: Math.min(n, 4) }, (_, i) => ({ index: i, name: names[i] || dn[i],
      color: (/^#[0-9a-f]{6}$/i.test(cols[i] || "") ? cols[i] : dc[i]).toLowerCase() }));
  }

  // ---------------------------------------------------------------- closest number: A-D ranges (in numranges.js, same as numranges.py)
  const { isNum, fmtNum, rangeLabel, rangeProblem, rangeIndex, makeRanges, tooPrecise, tooPreciseMsg } = window.GSBRanges;
  // the ranges a number question plays with: its own, or (setting on) the ones the hub makes
  const playRanges = (q, ri) => (q.ranges && q.ranges.length ? q.ranges : eff("number_auto_ranges", ri) && isNum(q.answer) ? makeRanges(q.answer, 4, q.id) : []);
  function blankQuiz() {
    return { format: 1, title: "My new quiz", settings: {}, rounds: [{ title: "Round 1", questions: [] }] };
  }

  // ---------------------------------------------------------------- talking to the hub
  async function api(path, body) {
    const opt = body === undefined ? { cache: "no-store" }
      : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
    const r = await fetch("../api/" + path, opt);
    const j = await r.json().catch(() => ({}));
    if (r.status === 401) { st.loggedIn = false; render(); throw new Error("Please log in again."); }
    if (!r.ok) throw new Error(j.error || "The hub didn't answer (error " + r.status + "). Try again.");
    return j;
  }
  async function upload(path, blob) {
    const r = await fetch("../api/" + path, { method: "POST", headers: { "Content-Type": "application/octet-stream", "X-GSB-Upload": "1" }, body: blob });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || "The hub didn't answer (error " + r.status + "). Try again.");
    return j;
  }
  async function loadList() {
    if (OFFLINE) return;
    try { st.quizzes = (await api("quizzes")).quizzes; } catch (e) { /* shown by login */ }
  }

  // ---------------------------------------------------------------- problems (same checks as the hub)
  function problems() {
    const out = [];
    if (!st.quiz) return out;
    if (!String(st.quiz.title || "").trim()) out.push({ msg: "Give the quiz a name (Quiz settings)", sel: "settings" });
    if (!allQuestions().length) out.push({ msg: "Add at least one question", sel: null });
    st.quiz.rounds.forEach((r, ri) => {
      if (!r.questions.length) out.push({ msg: `${r.title || "Round " + (ri + 1)} has no questions`, sel: [ri, -1] });
      r.questions.forEach((q, qi) => {
        const where = `Round ${ri + 1}, question ${qi + 1}`, sel = [ri, qi];
        if (!String(q.text || "").trim() && !q.picture && !q.sound) out.push({ msg: `${where}: write the question`, sel });
        if (q.kind === "media" && !q.picture && !q.sound) out.push({ msg: `${where}: add a picture or a sound`, sel });
        if (q.type === "choice") {
          const o = q.options || [];
          if (o.length < 2 || o.some(x => !String(x).trim())) out.push({ msg: `${where}: fill in every answer (at least A and B)`, sel });
          if (!LETTERS.slice(0, o.length).includes(q.correct)) out.push({ msg: `${where}: pick the right answer`, sel });
        }
        if (q.type === "number") {
          if (!isNum(q.answer)) out.push({ msg: `${where}: type the right number`, sel });
          else if (tooPrecise(q.answer)) out.push({ msg: `${where}: ${tooPreciseMsg(q.answer)}`, sel });
          const rs = q.ranges || [];
          if (!rs.length) { if (!eff("number_auto_ranges", ri)) out.push({ msg: `${where}: fill in the A-D ranges (or press "Make ranges")`, sel }); }
          else if (rangeProblem(rs)) out.push({ msg: `${where}: ${rangeProblem(rs)}`, sel });
          else if (isNum(q.answer) && rangeIndex(rs, q.answer) < 0) out.push({ msg: `${where}: the right number ${fmtNum(q.answer)} is in none of the ranges`, sel });
        }
        if (q.type === "picture_reveal" && !q.picture) out.push({ msg: `${where}: add the picture to reveal`, sel });
        for (const m of ["picture", "sound"]) {
          if (q[m] && !hasMedia(q[m])) out.push({ msg: `${where}: the ${m} file ${q[m].replace("media/", "")} is missing, add it again`, sel, warn: true });
        }
      });
    });
    return out;
  }
  function hasMedia(path) { return OFFLINE || st.media[path] ? !!st.media[path] : st.serverMedia.includes(path); }
  function mediaUrl(path) {
    if (st.media[path]) return st.media[path].url;
    return `../media/${encodeURIComponent(st.quizId)}/${path.split("/").map(encodeURIComponent).join("/")}`;
  }

  // ---------------------------------------------------------------- saving
  function changed(structural) {
    st.dirty = true;
    if (structural) renderForm();
    renderSide(); renderPane(); renderHeader();
    if (!OFFLINE) { clearTimeout(saveTimer); saveTimer = setTimeout(save, 1200); }
  }
  async function save() {
    clearTimeout(saveTimer);
    if (OFFLINE || !st.quiz) return;
    if (st.saving) { saveTimer = setTimeout(save, 400); return; }
    st.saving = true; st.saveErr = ""; renderHeader();
    const sentDirty = clone(st.quiz);
    try {
      const r = await api("quiz/save", { id: st.quizId, quiz: sentDirty });
      st.quizId = r.id; st.serverErrors = r.errors || []; st.serverWarnings = r.warnings || []; st.serverMedia = r.media || [];
      if (JSON.stringify(sentDirty) === JSON.stringify(st.quiz)) st.dirty = false;
    } catch (e) { st.saveErr = e.message; }
    st.saving = false;
    renderHeader(); renderPane();
  }
  async function ensureSaved() {
    if (OFFLINE) return true;
    if (!st.quizId || st.dirty) await save();
    return !!st.quizId && !st.saveErr;
  }
  addEventListener("beforeunload", e => { if (st.dirty && !TEST) { e.preventDefault(); e.returnValue = ""; } });

  function downloadBlob(blob, name) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }
  function fileSlug() {
    return (String(st.quiz.title || "quiz").normalize("NFKD").replace(/[^\w]+/g, "-").replace(/^-|-$/g, "").toLowerCase() || "quiz");
  }
  async function exportZip() {
    if (!OFFLINE) {
      if (!(await ensureSaved())) return toast("Could not save: " + st.saveErr);
      location.href = "../api/quiz/export?id=" + encodeURIComponent(st.quizId);
      return;
    }
    const enc = new TextEncoder();
    const files = [{ name: "quiz.json", data: enc.encode(JSON.stringify(st.quiz, null, 1)) }];
    const used = new Set(allQuestions().flatMap(x => [x.q.picture, x.q.sound]).filter(Boolean));
    for (const [path, m] of Object.entries(st.media)) if (used.has(path)) files.push({ name: path, data: m.bytes });
    downloadBlob(GSBZip.write(files), fileSlug() + ".zip");
    st.dirty = false; renderHeader();
    toast("Saved as " + fileSlug() + ".zip in your Downloads. Add it to the hub with \"Import a quiz .zip\".", true);
  }

  // ---------------------------------------------------------------- opening quizzes
  function openQuiz(quiz, id, media, server) {
    server = server || {};
    st.quiz = quiz; st.quizId = id; st.media = media || {};
    st.serverMedia = server.media || []; st.serverErrors = server.errors || []; st.serverWarnings = server.warnings || [];
    st.quiz.settings = st.quiz.settings || {};
    st.quiz.rounds = st.quiz.rounds || [];
    const first = allQuestions()[0];
    st.sel = first ? [first.ri, first.qi] : "settings";
    st.view = "edit"; st.dirty = false; st.stage = "question";
    render();
  }
  async function openFromHub(id) {
    try {
      const r = await api("quiz?id=" + encodeURIComponent(id));
      openQuiz(r.quiz, id, null, r);
    } catch (e) { toast(e.message); }
  }
  async function startFrom(quiz, media) {
    openQuiz(quiz, null, media);
    st.dirty = true;
    renderHeader();
    if (!OFFLINE) { await save(); loadList(); }
  }
  // a template's own pictures: data: URLs in template-media/<id>.js, loaded only when the template is picked (a <script>
  // tag, so it also works when the editor is opened from a folder on a PC) -> {path: {bytes, url}}, like a .zip's media
  const PIC_FAIL = "Couldn't copy the template's picture. Add it in the question yourself.";
  function loadTemplateUrls(t) {
    const have = () => (window.GSB_TEMPLATE_MEDIA || {})[t.id];
    if (!t.media_js || have()) return Promise.resolve(have() || {});
    return new Promise((ok, fail) => {
      const s = document.createElement("script");
      s.src = t.media_js;
      s.onload = () => (have() ? ok(have()) : fail(new Error("no pictures in " + t.media_js)));
      s.onerror = () => fail(new Error("can't load " + t.media_js));
      document.head.appendChild(s);
    });
  }
  async function templateMedia(t) {
    const media = {};
    let urls = {};
    try { urls = await loadTemplateUrls(t); } catch (e) { toast(PIC_FAIL); }
    for (const [path, url] of Object.entries(urls)) {
      const bin = atob(url.slice(url.indexOf(",") + 1)), bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      media[path] = { bytes, url };
    }
    return media;
  }
  async function fromTemplate(tid) {
    const t = D.templates.find(x => x.id === tid);
    if (!t) return;
    const quiz = clone(t.quiz), media = await templateMedia(t);
    if (OFFLINE || !Object.keys(media).length) return startFrom(quiz, media);
    // on the hub: save the new quiz, then upload the template's pictures into its media folder
    await startFrom(quiz);
    if (!st.quizId) return;
    try {
      for (const [path, m] of Object.entries(media)) {
        const r = await upload(`quiz/media?id=${encodeURIComponent(st.quizId)}&name=${encodeURIComponent(path.replace(/^media\//, ""))}`,
          new Blob([m.bytes], { type: mimeOf(path) }));
        if (r.path !== path) allQuestions().forEach(({ q }) => { for (const k of ["picture", "sound"]) if (q[k] === path) q[k] = r.path; });
      }
      await save();
      render();
    } catch (e) { toast(PIC_FAIL); }
  }

  async function importZipFile(file) {
    const buf = await file.arrayBuffer();
    if (!OFFLINE) {
      try {
        const r = await upload("quiz/import", new Blob([buf]));
        await loadList();
        toast(`Imported "${r.title}"` + (r.warnings.length ? ` (${r.warnings.length} note(s))` : ""), true);
        openFromHub(r.id);
      } catch (e) { toast("Import failed: " + e.message); }
      return;
    }
    try {
      const keep = n => n.endsWith("quiz.json") || /(^|\/)media\/[^/]+\.(jpe?g|png|gif|webp|svg|mp3|ogg|wav|m4a)$/i.test(n);
      const files = await GSBZip.read(buf, keep);
      const qname = Object.keys(files).find(n => n === "quiz.json" || /^[^/]+\/quiz\.json$/.test(n));
      if (!qname) throw new Error("This .zip has no quiz in it. Use one saved from the quiz editor.");
      const prefix = qname.slice(0, -"quiz.json".length);
      const quiz = JSON.parse(new TextDecoder().decode(files[qname]).replace(/^﻿/, ""));
      const media = {};
      for (const [n, bytes] of Object.entries(files)) {
        if (!n.startsWith(prefix + "media/")) continue;
        const path = n.slice(prefix.length);
        media[path] = { bytes, url: await toDataUrl(new Blob([bytes], { type: mimeOf(path) })) };
      }
      openQuiz(quiz, null, media);
    } catch (e) { toast("Could not open the zip: " + e.message); }
  }

  async function importCsvBytes(buf, name) {
    const res = GSBSheet.fromBytes(buf, "s");
    res.name = String(name || "spreadsheet").replace(/\.[^.]+$/, "");
    st.csv = res; st.view = "csv"; render();
  }
  function useCsv(into) {
    const res = st.csv;
    if (into && st.quiz) {
      for (const r of res.rounds) {
        for (const q of r.questions) q.id = newId() + "_" + Math.random().toString(36).slice(2, 5);
        const kindOfRound = x => (x.settings && x.settings.round_kind) || "normal";
        const same = st.quiz.rounds.find(x => x.title === r.title && kindOfRound(x) === kindOfRound(r));
        if (same) same.questions.push(...r.questions); else st.quiz.rounds.push(r);
      }
      st.csv = null; st.view = "edit"; render(); changed(true);
      toast(`Added ${res.count} questions`, true);
    } else {
      const quiz = blankQuiz();
      quiz.title = res.name; quiz.rounds = res.rounds;
      st.csv = null;
      startFrom(quiz);
      toast(`Made a quiz with ${res.count} questions`, true);
    }
  }

  // ---------------------------------------------------------------- pictures and sounds
  const mimeOf = p => ({ jpg: "image/jpeg", jpeg: "image/jpeg", png: "image/png", gif: "image/gif", webp: "image/webp", svg: "image/svg+xml",
    mp3: "audio/mpeg", ogg: "audio/ogg", wav: "audio/wav", m4a: "audio/mp4" }[p.split(".").pop().toLowerCase()] || "application/octet-stream");
  const toDataUrl = blob => new Promise(res => { const r = new FileReader(); r.onload = () => res(r.result); r.readAsDataURL(blob); });

  // big photos are made smaller (max 1920x1080) so the Pi shows them quickly
  async function shrinkPicture(file) {
    const ext = file.name.split(".").pop().toLowerCase();
    if (!["jpg", "jpeg", "png", "webp"].includes(ext)) return { blob: file, name: file.name };
    const url = URL.createObjectURL(file);
    try {
      const img = await new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = rej; i.src = url; });
      const k = Math.min(1, 1920 / img.naturalWidth, 1080 / img.naturalHeight);
      if (k >= 1 && file.size < 1.5 * 1024 * 1024) return { blob: file, name: file.name };
      const c = document.createElement("canvas");
      c.width = Math.round(img.naturalWidth * k); c.height = Math.round(img.naturalHeight * k);
      const g = c.getContext("2d");
      const asPng = ext === "png" && c.width * c.height < 1200000;
      if (!asPng) { g.fillStyle = "#000"; g.fillRect(0, 0, c.width, c.height); }
      g.drawImage(img, 0, 0, c.width, c.height);
      const blob = await new Promise(res => c.toBlob(res, asPng ? "image/png" : "image/jpeg", 0.85));
      return { blob, name: file.name.replace(/\.[^.]+$/, asPng ? ".png" : ".jpg") };
    } catch (e) { return { blob: file, name: file.name }; }
    finally { URL.revokeObjectURL(url); }
  }

  async function addMedia(kind, file) {
    const q = selQ();
    if (!q || !file) return;
    const ext = "." + file.name.split(".").pop().toLowerCase();
    const okExt = kind === "picture" ? D.picture_ext : D.sound_ext;
    if (!okExt.includes(ext)) return toast(`That file type can't be used. ${kind === "picture" ? "Pictures" : "Sounds"}: ${okExt.join(" ")}`);
    let { blob, name } = kind === "picture" ? await shrinkPicture(file) : { blob: file, name: file.name };
    if (blob.size > 20 * 1024 * 1024) return toast("The file is too large (max 20 MB)");
    if (kind === "sound" && blob.size > 5 * 1024 * 1024) toast("Tip: a short clip (under 30 seconds) loads faster on the hub", true);
    if (OFFLINE) {
      const clean = name.normalize("NFKD").replace(/[^\w.-]+/g, "-");
      let path = "media/" + clean, n = 2;
      while (st.media[path]) path = "media/" + clean.replace(/(\.[^.]+)$/, `-${n++}$1`);
      const bytes = new Uint8Array(await blob.arrayBuffer());
      st.media[path] = { bytes, url: await toDataUrl(new Blob([bytes], { type: mimeOf(path) })) };
      q[kind] = path;
    } else {
      if (!(await ensureSaved())) return toast("Could not save: " + st.saveErr);
      try {
        const r = await upload(`quiz/media?id=${encodeURIComponent(st.quizId)}&name=${encodeURIComponent(name)}`, blob);
        q[kind] = r.path;
        if (!st.serverMedia.includes(r.path)) st.serverMedia.push(r.path);
      } catch (e) { return toast("Upload failed: " + e.message); }
    }
    changed(true);
  }

  // ---------------------------------------------------------------- selection
  function selQ() {
    if (!Array.isArray(st.sel) || st.sel[1] < 0) return null;
    const r = st.quiz.rounds[st.sel[0]];
    return r ? r.questions[st.sel[1]] || null : null;
  }
  function select(sel) { st.sel = sel; st.stage = "question"; renderSide(); renderForm(); renderPane(); }

  // ---------------------------------------------------------------- preview (the real show page)
  function snapshot() {
    const quiz = st.quiz, s = k => play(k, Array.isArray(st.sel) ? st.sel[0] : null);
    const players = DEMO.map((n, i) => ({ id: i + 1, name: n, color: D.palette[i].color, color_name: D.palette[i].name,
      slot: i + 1, named: true, score: [2400, 1800, 1500, 900, 600, 0][i], connected: true }));
    const base = { v: 1, role: "show", paused: false, players, ranking: players.map(p => p.id), radio: { connected: true },
      theme: s("theme"), join_mode: s("join_mode"), host_url: null, sound: { on: false, muted: false, volume: 0 },
      media_urls: {} };
    const rounds = quiz.rounds.map(r => ({ title: r.title, questions: r.questions.length }));
    const q = selQ();
    if (!q) {
      return Object.assign(previewTeams(base, null, null), { phase: "lobby",
        quiz: { id: st.quizId || "draft", title: quiz.title, rounds, round_index: null, question_index: null } });
    }
    for (const m of [q.picture, q.sound]) if (m) base.media_urls[m] = mediaUrl(m);
    const [ri, qi] = st.sel, answer = st.stage === "answer";
    const qd = { id: q.id, type: q.type, text: q.text, picture: q.picture, sound: q.sound, options: q.type === "choice" ? q.options : null,
      correct: q.correct, answer: q.answer || null };
    let mode;
    if (q.type === "buzz") {
      qd.points = q.points != null ? q.points : s("buzz_points");
      mode = answer ? { type: "buzz", state: "done", attempts: [{ player: 1, right: true }], skipped: false, locked_out: [] }
        : { type: "buzz", state: "open", open: true, locked_out: [], attempts: [], queue: [],
            time_left_ms: q.time ? q.time * 1000 : (s("buzz_time_limit_s") ? s("buzz_time_limit_s") * 1000 : null) };
    } else if (q.type === "picture_reveal") {
      // the preview shows step 3 (or the last step when there are fewer), worth what step 3 is worth
      const steps = s("reveal_steps"), hi = q.points != null ? q.points : s("reveal_points_max");
      const lo = q.points != null && s("reveal_points_max") ? Math.round(q.points * s("reveal_points_min") / s("reveal_points_max")) : s("reveal_points_min");
      const step = Math.min(3, steps), now = Math.round((hi - (hi - lo) * (step - 1) / Math.max(1, steps - 1)) / 10) * 10;
      qd.points = now;
      const reveal = { step, steps, step_s: s("reveal_step_s"), style: s("reveal_style"), running: true, points_now: now, points_max: hi, points_min: lo };
      mode = answer ? { type: "picture_reveal", state: "done", attempts: [{ player: 1, right: true }], skipped: false, locked_out: [], reveal }
        : { type: "picture_reveal", state: "open", open: true, locked_out: [], attempts: [], queue: [], reveal,
            time_left_ms: q.time ? q.time * 1000 : (s("buzz_time_limit_s") ? s("buzz_time_limit_s") * 1000 : null) };
    } else {
      const tf = q.type === "truefalse", num = q.type === "number";
      const ranges = num ? playRanges(q, ri) : null;
      if (num) qd.options = ranges.map(rangeLabel);
      const buttons = tf ? [s("true_button"), s("false_button")] : LETTERS.slice(0, (qd.options || []).length);
      const ri0 = num && isNum(q.answer) ? rangeIndex(ranges, q.answer) : -1;
      const right = tf ? (q.correct ? s("true_button") : s("false_button")) : num ? (ri0 >= 0 ? LETTERS[ri0] : null) : q.correct;
      const near = num && ri0 >= 0 && s("number_near_points_pct") ? [ri0 - 1, ri0 + 1].filter(j => j >= 0 && j < ranges.length).map(j => LETTERS[j]) : [];
      if (num) { qd.correct = right; qd.answer = isNum(q.answer) ? fmtNum(q.answer) : null; }
      const t = (q.time || s(tf ? "truefalse_time_s" : "choice_time_s")) * 1000;
      const other = buttons.find(b => b !== right && !near.includes(b)) || buttons[0];
      const picks = [right, near[0] || right, other, right, buttons[buttons.length - 1], near[near.length - 1] || right];
      const kind = s(num ? "number_points" : "choice_points");
      const maxP = q.points != null ? q.points : (kind === "fixed" ? s("choice_fixed_points") : s("choice_points_max"));
      qd.points = maxP;
      mode = { type: q.type, buttons, true_button: s("true_button"), false_button: s("false_button"),
        state: answer ? "closed" : "open", answered: answer ? [1, 2, 3, 4, 5, 6] : [1, 2, 4], answered_count: answer ? 6 : 3,
        players_total: 6, time_left_ms: answer ? 0 : Math.round(t * 0.6), time_total_ms: t };
      if (answer) {
        mode.split = {}; mode.results = {};
        picks.forEach((b, i) => {
          if (!b) return;
          mode.split[b] = (mode.split[b] || 0) + 1;
          const full = Math.max(0, maxP - i * 40);
          mode.results[i + 1] = { btn: b, points: b === right ? full : near.includes(b) ? Math.round(full * s("number_near_points_pct") / 100 / 10) * 10 : 0 };
        });
        if (!s("show_answer_split")) delete mode.split;
        if (num) { mode.near = near; mode.near_pct = s("number_near_points_pct"); }
      }
    }
    previewTeams(base, mode, s("team_choice_score"));
    if (s("round_kind") === "speed") {          // speed round: the round clock (shown at 70 %) and the question count
      const total = s("speed_round_s") * 1000, left = Math.round(total * 0.7);
      base.speed = { left_ms: left, total_ms: total, count: qi + 1, over: false };
      Object.assign(mode, { speed_left_ms: left, speed_total_ms: total });
    }
    if (isWager(q, ri)) previewWager(base, mode, qd, q, ri);
    const quizInfo = { id: st.quizId || "draft", title: quiz.title, rounds, round_index: ri, question_index: qi, round_title: quiz.rounds[ri].title };
    if (isElim(ri)) {
      const right = q.type === "truefalse" ? (q.correct ? s("true_button") : s("false_button")) : qd.correct;
      previewElim(base, mode, ri, answer, right);
      if (st.stage === "winner") return Object.assign(base, { phase: "scores", question: null, mode: null, quiz: quizInfo });
    }
    if (isLightning(q, ri)) previewLightning(base, mode, qd, q, ri);
    return Object.assign(base, { phase: answer ? "reveal" : "question", question: qd, mode, quiz: quizInfo });
  }
  // elimination: the demo players' lives (one is out), a life lost for a wrong answer, or the winner screen
  function previewElim(snap, mode, ri, answer, right) {
    const start = eff("lives", ri), lv = [start, Math.max(1, start - 1), start, 1, 0, Math.max(0, start - 2)];
    const lives = {};
    snap.players.forEach((p, i) => { lives[p.id] = lv[i]; });
    let lost = [];
    if (answer && mode.results) {
      lost = Object.entries(mode.results).filter(([id, r]) => lives[id] > 0 && r.btn !== right).map(([id]) => +id);
      lost.forEach(id => { lives[id] -= 1; });
    }
    const teamOfId = id => (snap.players.find(p => p.id === id) || {}).team;
    let alive = Object.keys(lives).map(Number).filter(id => lives[id] > 0);
    const el = { lives, start, out: [], over: false, winners: [], win_teams: [], lost_now: lost, saved: false, left: 0,
      end: eff("elimination_end", ri), watch: eff("out_players_watch", ri), points: eff("elimination_win_points", ri), by_team: !!snap.teams };
    if (st.stage === "winner") {                  // the last one standing: Alex (and the team Alex plays in)
      Object.keys(lives).forEach(id => { lives[id] = +id === 1 ? Math.min(2, start) : 0; });
      alive = [1];
      Object.assign(el, { over: true, lost_now: [], winners: [1], win_teams: snap.teams ? [teamOfId(1)] : [] });
    }
    el.out = Object.keys(lives).map(Number).filter(id => lives[id] <= 0);
    el.left = snap.teams ? new Set(alive.map(teamOfId)).size : alive.length;
    if (el.watch && mode && mode.players_total) {
      mode.players_total -= el.out.length;
      if (mode.answered) { mode.answered = mode.answered.filter(id => !el.out.includes(id)); mode.answered_count = mode.answered.length; }
    }
    snap.elimination = el;
  }
  // lightning bonus: the leader (Alex, or the leading team) plays; the questions before this one were right
  function previewLightning(snap, mode, qd, q, ri) {
    const start = eff("lightning_start_pot", ri), qs = st.quiz.rounds[ri].questions.length;
    const n = Math.max(1, Math.min(eff("lightning_questions", ri), qs)), k = Math.min(st.sel[1], n - 1);
    const pick = eff("lightning_player", ri), intro = st.stage === "intro", answer = st.stage === "answer";
    const team = snap.teams ? snap.team_ranking[0] : null, chosen = pick === "leader" || !intro;
    const who = snap.teams ? (chosen ? snap.teams[team].members : []) : (chosen ? [1] : []);
    let right = intro ? 0 : k, pot = right ? start * Math.pow(2, right - 1) : 0;
    const lt = { player: !snap.teams && chosen ? 1 : null, team: snap.teams && chosen ? team : null, players: who, pot, next_pot: right ? pot * 2 : start,
      right, asked: right, count: intro ? 1 : k + 1, questions: n, over: false, result: null, started: !intro, awarded: 0, last: null,
      wrong: eff("lightning_wrong", ri), time_s: eff("lightning_time_s", ri), pick, ladder: [...Array(n).keys()].map(i => start * Math.pow(2, i)) };
    snap.lightning = lt;
    qd.points = null;
    delete mode.team_results;
    if (intro) {
      mode.state = "intro";
      Object.assign(qd, { text: "", picture: null, sound: null, options: null });
      return;
    }
    const t = lt.time_s * 1000, p1 = who[0] || 1;
    if (q.type === "buzz") {
      if (!answer) Object.assign(mode, { state: "buzzed", winner: p1, open: false, countdown_ms: Math.round(t * 0.6), countdown_total_ms: t });
      else mode.attempts = [{ player: p1, right: true }];
    } else {
      Object.assign(mode, { answered: answer ? [p1] : [], answered_count: answer ? 1 : 0, players_total: 1, time_total_ms: t, time_left_ms: answer ? 0 : Math.round(t * 0.6) });
      if (answer) {
        const btn = q.type === "truefalse" ? (q.correct ? play("true_button", ri) : play("false_button", ri)) : qd.correct;
        mode.results = { [p1]: { btn, right: true, points: 0 } };
        mode.split = Object.fromEntries((mode.buttons || []).map(b => [b, b === btn ? 1 : 0]));
      }
    }
    if (answer) {
      lt.right = right + 1; lt.asked = lt.right; lt.pot = right ? pot * 2 : start; lt.next_pot = lt.pot * 2;
      if (lt.right >= n) Object.assign(lt, { over: true, result: "won", awarded: lt.pot });
    }
  }
  // final wager: the demo players' bets (A-D cycle), the bet screen on the "Bets" stage, +/- the bet at the reveal
  function wagerSteps(ri) {
    const v = String(eff("wager_steps", ri)).replace(/[\s%]/g, "").split(",").filter(x => x !== "").map(Number);
    return v.length >= 2 && v.length <= 4 && v.every(x => Number.isInteger(x) && x >= 1 && x <= 100) ? v : SET.wager_steps.default.split(",").map(Number);
  }
  function previewWager(snap, mode, qd, q, ri) {
    const steps = wagerSteps(ri), byTeam = !!snap.teams && eff("wager_teams", ri) === "team";
    const letters = LETTERS.slice(0, steps.length), cyc = ["D", "B", "C", "A", "B", "D"].map(b => (letters.includes(b) ? b : letters[0]));
    const keys = byTeam ? snap.teams.map(t => t.index) : snap.players.map(p => p.id);
    const scoreOf = k => (byTeam ? snap.teams[k].score : snap.players.find(p => p.id === k).score);
    const stakes = {};
    keys.forEach((k, i) => { const b = cyc[i % cyc.length], pct = steps[LETTERS.indexOf(b)]; stakes[k] = { btn: b, pct, points: Math.round(scoreOf(k) * pct / 100) }; });
    const cat = String(q.category || "").trim() || st.quiz.rounds[ri].title;
    const betting = st.stage === "bets";
    mode.wager = { phase: betting ? "betting" : st.stage === "answer" ? "done" : "question", steps, by_team: byTeam, category: cat,
      bet_count: Math.max(1, keys.length - 1), bet_total: keys.length, betted: keys.slice(0, Math.max(1, keys.length - 1)), no_bet: eff("wager_no_bet", ri) };
    qd.points = null;
    if (betting) {
      const t = eff("wager_bet_time_s", ri) * 1000;
      Object.assign(mode, { state: "betting", open: true, buttons: letters, answered: [], answered_count: 0, time_left_ms: Math.round(t * 0.6), time_total_ms: t });
      Object.assign(qd, { text: "", picture: null, sound: null, options: null });
      return;
    }
    if (st.stage !== "answer" || !mode.results) return;
    mode.wager.stakes = stakes;
    const right = q.type === "truefalse" ? (q.correct ? play("true_button", ri) : play("false_button", ri)) : qd.correct;
    if (byTeam) {
      mode.team_results = {}; mode.team_score_way = "wager";
      for (const t of snap.teams) {
        const first = t.members.find(id => mode.results[id]), ok = first != null && mode.results[first].btn === right;
        mode.team_results[t.index] = ok ? stakes[t.index].points : -stakes[t.index].points;
      }
      for (const r of Object.values(mode.results)) r.points = 0;
    } else {
      for (const [id, r] of Object.entries(mode.results)) r.points = r.btn === right ? stakes[id].points : -stakes[id].points;
    }
  }

  // teams on: the demo players take turns into the teams (as the hub fills the smallest team), team scores = sums
  function previewTeams(snap, mode, way) {
    const n = quizEff("teams");
    if (!(n >= 2)) return snap;
    const teams = teamList(n);
    snap.players.forEach((p, i) => { p.team = i % teams.length; });
    snap.teams = teams.map(t => {
      const members = snap.players.filter(p => p.team === t.index).map(p => p.id);
      return Object.assign(t, { members, score: snap.players.filter(p => p.team === t.index).reduce((a, p) => a + p.score, 0) });
    });
    snap.team_ranking = snap.teams.slice().sort((a, b) => b.score - a.score || a.index - b.index).map(t => t.index);
    snap.team_pick = quizEff("team_pick");
    if (mode && mode.results) {
      mode.team_results = {}; mode.team_score_way = way;
      for (const t of snap.teams) {
        const pts = t.members.map(id => (mode.results[id] || {}).points || 0);
        mode.team_results[t.index] = !pts.length ? 0 : way === "best" ? Math.max(...pts)
          : way === "average" ? Math.round(pts.reduce((a, b) => a + b, 0) / pts.length / 10) * 10 : pts.reduce((a, b) => a + b, 0);
      }
    }
    return snap;
  }
  function pushPreview() {
    clearTimeout(previewTimer);
    previewTimer = setTimeout(() => {
      const f = document.getElementById("preview");
      if (f && previewReady && f.contentWindow && st.quiz) f.contentWindow.postMessage({ gsbSnapshot: snapshot() }, "*");
    }, 120);
  }
  addEventListener("message", e => {
    const f = document.getElementById("preview");
    if (f && e.source === f.contentWindow && e.data && e.data.gsbPreviewReady) { previewReady = true; pushPreview(); }
  });

  // ---------------------------------------------------------------- drawing
  function render() {
    if (!st.loggedIn) { app.innerHTML = loginView(); return; }
    if (st.view === "home") app.innerHTML = headerHtml() + homeView();
    else if (st.view === "csv") app.innerHTML = headerHtml() + csvView();
    else if (st.view === "ai") app.innerHTML = headerHtml() + aiView();
    else {
      previewReady = false;
      app.innerHTML = headerHtml() + `<div class="ed"><nav id="side" class="side"></nav><section id="form" class="form"></section>
        <aside class="pane"><div class="lbl">Live preview</div>
        <div class="pv"><iframe id="preview" title="Preview of the big screen" src="../show/index.html?preview=1" tabindex="-1"></iframe></div>
        <div id="stage-btns" class="seg"></div><div id="probs"></div></aside></div>`;
      renderSide(); renderForm(); renderPane();
    }
    runTestActions();
  }

  function headerHtml() {
    let status = "", btns = "";
    if (st.view !== "home") btns += `<button class="sbtn" data-act="home">&#8592; My quizzes</button>`;
    if (st.quiz && st.view === "edit") {
      if (OFFLINE) status = st.dirty ? '<span class="dot warn"></span>Not saved yet: use "Save as .zip"' : '<span class="dot"></span>No unsaved changes';
      else if (st.saving) status = '<span class="dot warn"></span>Saving&hellip;';
      else if (st.saveErr) status = `<span class="dot bad"></span>Not saved: ${esc(st.saveErr)}`;
      else status = st.dirty ? '<span class="dot warn"></span>Changes not saved yet' : '<span class="dot"></span>All changes saved';
      btns += OFFLINE ? `<button class="sbtn primary" data-act="export">Save as .zip</button>`
        : `<button class="sbtn" data-act="export">Download .zip</button><button class="sbtn primary" data-act="save">Save</button>`;
    }
    return `<header class="hdr" id="hdr"><span class="brand">QUIZ <b>EDITOR</b></span>
      ${st.quiz && st.view === "edit" ? `<span class="qt">${esc(st.quiz.title)}</span>` : ""}
      <span class="info" id="status">${status}</span><span class="hbtns">${btns}</span></header>
      ${OFFLINE ? '<div class="banner off">Opened from this PC. "Save as .zip" downloads your quiz; add it to the hub with "Import a quiz .zip".</div>' : ""}`;
  }
  function renderHeader() {
    const h = document.getElementById("hdr");
    if (h) h.outerHTML = headerHtml().split("</header>")[0] + "</header>";
  }

  function loginView() {
    return `<main class="narrow"><div class="login"><h1>QUIZ <b>EDITOR</b></h1><div class="sub" style="text-align:center">Log in with the host password from the hub's small screen.</div>
      <input id="pw" type="password" placeholder="Password" autocomplete="current-password">
      <button class="btn primary big" data-act="login">Log in</button><div class="err">${esc(st.loginErr)}</div></div></main>`;
  }

  function homeView() {
    let h = '<main class="home">';
    if (!OFFLINE) {
      h += `<h2>Your quizzes on the hub</h2><div class="list">` + (st.quizzes.length ? st.quizzes.map(q => `
        <div class="qrow"><span class="t">${esc(q.title)}<small>${q.ok ? q.questions + " questions" : '<span class="badge">NEEDS FIXING</span> ' + esc(q.error)}</small></span>
        <button class="sbtn primary" data-act="open" data-id="${esc(q.id)}">Edit</button>
        <a class="sbtn" href="../api/quiz/export?id=${encodeURIComponent(q.id)}">Download .zip</a>
        ${st.armed === "del:" + q.id ? `<button class="sbtn confirm" data-act="delete" data-id="${esc(q.id)}">Tap again to delete</button>`
          : `<button class="sbtn ghost" data-act="arm" data-key="del:${esc(q.id)}">Delete</button>`}</div>`).join("")
        : '<div class="card sub">No quizzes yet. Make one below.</div>') + "</div>";
    }
    h += `<h2>Make a new quiz</h2><div class="tpls">
      <button class="tpl" data-act="blank"><b>Blank quiz</b><span>Start from nothing.</span></button>` +
      D.templates.map(t => `<button class="tpl" data-act="tpl" data-id="${esc(t.id)}"><b>${esc(t.title)}</b><span>${esc(t.description)}</span>
        <em>${t.quiz.rounds.reduce((a, r) => a + r.questions.length, 0)} example questions</em></button>`).join("") +
      `<button class="tpl" data-act="ai"><b>Make it with AI</b><span>Pick a topic, copy the instruction into any AI chat and paste its answer back.</span><em>Optional</em></button></div>`;
    h += `<h2>Bring in a quiz</h2><div class="tpls two">
      <label class="tpl"><b>Import a quiz .zip</b><span>${OFFLINE ? "Open a quiz you saved or downloaded before." : "A quiz saved from the editor (from this hub, another hub or a PC)."}</span>
        <input type="file" accept=".zip" data-act="zipfile" class="hidden"></label>
      <label class="tpl"><b>Import a spreadsheet</b><span>Questions typed in Excel or Google Sheets, saved as CSV. One row per question.</span>
        <input type="file" accept=".csv,.txt" data-act="csvfile" class="hidden"></label></div>
      <div class="card"><b>Spreadsheet template</b><div class="sub" style="margin:4px 0 10px">The right columns and one example row for each kind of question. Fill it in, save it as CSV, then import it here.</div>
      <div class="row2" style="max-width:520px"><a class="btn" href="files/quiz-template.xlsx" download>Download .xlsx</a><a class="btn ghost" href="files/quiz-template.csv" download>Download .csv</a></div></div>`;
    return h + "</main>";
  }

  // ---------------------------------------------------------------- optional: make a quiz with AI
  function aiView() {
    const a = st.ai, ai = D.ai;
    const opt = (v, label, cur) => `<option value="${esc(v)}"${String(v) === String(cur) ? " selected" : ""}>${esc(label)}</option>`;
    const nums = (max, cur) => Array.from({ length: max }, (_, i) => opt(i + 1, i + 1, cur)).join("");
    const chip = (t, label) => `<button class="chip ${a.types.includes(t) ? "on" : ""}" data-act="ai-type" data-v="${t}">${label}</button>`;
    const extra = GSBAI.extraCount(a, ai), maxCount = ai.max_questions - extra;
    const spChip = s => `<button class="chip ${a.specials.includes(s.id) ? "on" : ""}" data-act="ai-special" data-v="${s.id}">${esc(s.label)} +${s.count}</button>`;
    let auto;
    if (OFFLINE) auto = '<div class="sub">Making it automatically works in the editor on the hub.</div>';
    else if (!a.info) auto = '<div class="sub">Checking&hellip;</div>';
    else if (!a.info.has_key) auto = '<div class="sub">Optional: save an AI key on the host page (AI quiz maker) to make quizzes here in one step.</div>';
    else auto = `<div class="sub">Uses the AI key saved on the hub (billed to that account). Needs a LAN cable with internet in the hub.</div>
      ${a.busy ? '<div class="waitbox">Making the quiz&hellip; this can take a minute or two.</div>'
        : `<button class="btn primary big" data-act="ai-make">Make it automatically</button>`}`;
    return `<main class="home ai-main"><h2>Make a quiz with AI</h2><div class="sub" style="margin:-6px 0 14px">Optional. The AI writes the text; you check it, and add pictures or sounds yourself.</div>
      <div class="ai">
      <div class="card">
        <div><span class="step">1</span><b>What should the quiz be about?</b></div>
        <label class="field"><span>Topic</span><input data-ai="topic" value="${esc(a.topic)}" placeholder="For example: retro video games from the 80s and 90s" maxlength="300"></label>
        <div class="row3f">
          <label class="field"><span>Questions${extra ? " (normal rounds)" : ""}</span><select data-ai="count">${nums(maxCount, a.count)}</select></label>
          <label class="field"><span>Rounds</span><select data-ai="rounds">${nums(ai.max_rounds, a.rounds)}</select></label>
          <label class="field"><span>Language</span><select data-ai="language">${ai.languages.map(l => opt(l, l, a.language)).join("")}</select></label>
        </div>
        <label class="field"><span>Players</span><select data-ai="level">${ai.levels.map(l => opt(l.id, l.label, a.level)).join("")}</select></label>
        <div class="field"><span>Kinds of questions</span><div class="chips">${chip("buzz", "Buzz-in")}${chip("choice", "Multiple choice")}${chip("truefalse", "True / false")}${chip("number", "Closest number")}</div></div>
        <div class="field"><span>Special rounds (optional, after the normal rounds)</span><div class="chips">${ai.specials.map(spChip).join("")}</div>
          ${extra ? `<div class="sub">${a.count} + ${extra} in special rounds = ${a.count + extra} questions (${ai.max_questions} at most)</div>` : ""}</div>
        <div class="card auto"><b>Or make it automatically</b>${auto}<div class="err" style="text-align:left">${esc(a.err)}</div></div>
      </div>
      <div class="card">
        <div><span class="step">2</span><b>Copy this instruction into any AI chat</b></div>
        <label class="field"><textarea id="ai-prompt" class="prompt" readonly>${esc(GSBAI.buildPrompt(a, D))}</textarea></label>
        <button class="btn big" data-act="ai-copy">Copy the instruction</button>
        <div><span class="step">3</span><b>Paste the AI's answer here</b></div>
        <label class="field"><textarea id="ai-paste" data-ai="paste" placeholder="Paste the table the AI wrote&hellip;">${esc(a.paste)}</textarea></label>
        <div class="row2"><button class="btn primary big" data-act="ai-check">Check it</button>
          <label class="btn ghost big">Import a .csv file<input type="file" accept=".csv,.txt" data-act="aicsvfile" class="hidden"></label></div>
      </div></div>
      <button class="btn ghost" data-act="home" style="margin-top:14px">Cancel</button></main>`;
  }
  async function openAi() {
    st.view = "ai"; st.ai.err = ""; render();
    if (!OFFLINE) {
      try { st.ai.info = await api("ai"); } catch (e) { st.ai.info = { has_key: false }; }
      if (st.view === "ai") render();
    }
  }
  function aiPrompt() { const p = $("#ai-prompt"); if (p) p.value = GSBAI.buildPrompt(st.ai, D); }
  // the box serves plain http (not a "secure" page), where navigator.clipboard doesn't exist: copy the old way
  async function copyText(text) {
    try { if (navigator.clipboard && window.isSecureContext) { await navigator.clipboard.writeText(text); return true; } } catch (e) { /* old way */ }
    const ta = document.createElement("textarea");
    ta.value = text; ta.setAttribute("readonly", ""); ta.style.cssText = "position:fixed;left:-9999px;top:0;opacity:0";
    document.body.appendChild(ta); ta.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch (e) { ok = false; }
    ta.remove();
    return ok;
  }
  function aiCheck(text, name) {
    const res = GSBSheet.fromText(GSBSheet.cleanPaste(text), "s");
    res.name = name || (st.ai.topic.trim() || "AI quiz").slice(0, 60);
    res.fromAi = true;
    st.csv = res; st.view = "csv"; render();
  }
  async function aiMake() {
    const a = st.ai;
    if (!a.topic.trim()) { a.err = "Write a topic first."; return render(); }
    a.busy = true; a.err = ""; render();
    try {
      const r = await api("ai/make", { topic: a.topic, count: a.count, rounds: a.rounds, types: a.types, specials: a.specials, level: a.level, language: a.language });
      a.busy = false;
      await startFrom(r.quiz);
      let msg = `Made ${r.count} question${r.count === 1 ? "" : "s"}`;
      if (r.errors.length) msg += `; ${r.errors.length} need fixing (see Problems)`;
      if (r.media_ideas) msg += `; ${r.media_ideas} picture/sound idea(s) are in the host notes`;
      toast(msg, !r.errors.length);
    } catch (e) { a.busy = false; a.err = e.message; if (st.view === "ai") render(); }
  }

  function csvView() {
    const r = st.csv;
    const rounds = r.rounds.map(x => `${esc(x.title)} (${x.questions.length})`).join(", ");
    let h = `<main class="home"><h2>${r.fromAi ? "The AI's answer" : "Spreadsheet"}: ${esc(r.name)}</h2><div class="card">
      <div class="big">${r.count} question${r.count === 1 ? "" : "s"} found</div>
      <div class="sub">${rounds ? "Rounds: " + rounds : ""}</div></div>`;
    if (r.problems.length) {
      h += `<div class="card warnbox"><b>${r.skipped ? r.skipped + " row(s) have a problem and will be left out" : "Problem"}</b>
        <div class="sub" style="margin:4px 0 8px">${r.fromAi ? "Send the AI a fix-up message and paste its new answer, or go on without these rows."
          : "Fix them in the spreadsheet and import it again, or go on without them."}</div>
        <table class="ptab"><tr><th>Row</th><th>Problem</th></tr>${r.problems.map(p => `<tr><td>${p.row}</td><td>${esc(p.msg)}</td></tr>`).join("")}</table>
        ${r.fromAi ? `<div class="row2" style="margin-top:10px"><button class="btn" data-act="ai-fix">Copy a fix-up message for the AI</button><button class="btn ghost" data-act="ai-back">Back to paste a new answer</button></div>` : ""}</div>`;
    }
    const media = r.rounds.flatMap(x => x.questions).filter(q => q.picture || q.sound).length;
    if (media) h += `<div class="card sub">${media} question(s) name a picture or sound file. Add those files in the editor after the import.</div>`;
    const special = r.rounds.filter(x => x.settings && x.settings.round_kind);
    if (special.length) h += `<div class="card sub">Special rounds: ${special.map(x => `${esc(x.title)} (${esc({ speed: "speed round", wager: "final wager", elimination: "elimination", lightning: "lightning bonus" }[x.settings.round_kind] || x.settings.round_kind)})`).join(", ")}. Their rules can be changed in each round's panel.</div>`;
    h += `<div class="row2">${r.count ? `<button class="btn primary big" data-act="csv-new">Make a new quiz from it</button>` : ""}
      ${r.count && st.quiz ? `<button class="btn big" data-act="csv-add">Add to "${esc(st.quiz.title)}"</button>` : ""}</div>
      <button class="btn ghost" data-act="home">Cancel</button></main>`;
    return h;
  }

  function renderSide() {
    const el = document.getElementById("side");
    if (!el) return;
    const probs = problems();
    const bad = new Set(probs.filter(p => Array.isArray(p.sel)).map(p => p.sel.join(",")));
    const icon = { buzz: "&#9889;", choice: "ABCD", truefalse: "T/F", media: "&#127912;", number: "123", picture_reveal: "&#9638;" };
    let h = `<button class="nav ${st.sel === "settings" ? "on" : ""}" data-act="sel" data-sel="settings"><b>&#9881; Quiz settings</b><small>Name, points, timers, rules</small></button>`;
    st.quiz.rounds.forEach((r, ri) => {
      h += `<div class="rnd"><button class="nav rhead ${Array.isArray(st.sel) && st.sel[0] === ri && st.sel[1] === -1 ? "on" : ""}" data-act="sel" data-sel="${ri},-1">${esc(r.title || "Round " + (ri + 1))}${{ speed: " <small>&middot; speed round</small>", wager: " <small>&middot; final wager</small>", elimination: " <small>&middot; elimination</small>", lightning: " <small>&middot; lightning bonus</small>" }[eff("round_kind", ri)] || ""}</button>`;
      r.questions.forEach((q, qi) => {
        const on = Array.isArray(st.sel) && st.sel[0] === ri && st.sel[1] === qi;
        h += `<button class="nav q ${on ? "on" : ""}" data-act="sel" data-sel="${ri},${qi}"><span class="ic">${icon[kindOf(q)]}</span>
          <span class="tx">${qi + 1}. ${esc(q.text || (q.picture ? "(picture)" : q.sound ? "(sound)" : "(empty)"))}</span>${bad.has(ri + "," + qi) ? '<span class="pd"></span>' : ""}</button>`;
      });
      h += `<button class="nav add" data-act="addq" data-r="${ri}">+ Add a question</button></div>`;
    });
    h += `<button class="nav add" data-act="addr">+ Add a round</button>`;
    el.innerHTML = h;
  }

  function renderPane() {
    const pb = document.getElementById("probs"), sb = document.getElementById("stage-btns");
    if (!pb) return;
    const q = selQ();
    if (st.stage === "bets" && !(q && isWager(q, st.sel[0]))) st.stage = "question";
    if (st.stage === "intro" && !(q && isLightning(q, st.sel[0]))) st.stage = "question";
    if (st.stage === "winner" && !(q && isElim(st.sel[0]))) st.stage = "question";
    const stBtn = (v, label) => `<button class="sbtn ${st.stage === v ? "primary" : ""}" data-act="stage" data-v="${v}">${label}</button>`;
    sb.innerHTML = q ? (isWager(q, st.sel[0]) ? stBtn("bets", "Bets") : "") + (isLightning(q, st.sel[0]) ? stBtn("intro", "Who plays") : "") +
      `<button class="sbtn ${st.stage === "question" ? "primary" : ""}" data-act="stage" data-v="question">Question</button>
      <button class="sbtn ${st.stage === "answer" ? "primary" : ""}" data-act="stage" data-v="answer">Answer shown</button>` +
      (isElim(st.sel[0]) ? stBtn("winner", "Last one standing") : "") : "";
    const list = problems().map(p => ({ ...p, cls: p.warn ? "warn" : "bad" }));
    for (const e of st.serverErrors) if (!list.length) list.push({ msg: e, cls: "bad" });
    for (const w of st.serverWarnings) if (!/is missing/.test(w)) list.push({ msg: w, cls: "warn" });
    pb.innerHTML = list.length ? `<div class="lbl" style="margin-top:14px">To fix before the show (${list.length})</div><div class="plist">` +
      list.map(p => `<button class="pitem ${p.cls}" data-act="sel" data-sel="${Array.isArray(p.sel) ? p.sel.join(",") : p.sel || ""}">${esc(p.msg)}</button>`).join("") + "</div>"
      : `<div class="okbox">&#10003; Ready to play: no problems found.</div>`;
    pushPreview();
  }

  // ---------------------------------------------------------------- the middle column
  function renderForm() {
    const el = document.getElementById("form");
    if (!el) return;
    if (st.sel === "settings") el.innerHTML = settingsForm();
    else if (Array.isArray(st.sel) && st.sel[1] === -1) el.innerHTML = roundForm();
    else if (selQ()) el.innerHTML = questionForm();
    else el.innerHTML = '<div class="card sub">Pick a question on the left, or add one.</div>';
  }

  function roundForm() {
    const ri = st.sel[0], r = st.quiz.rounds[ri], own = Object.keys(r.settings || {}).filter(k => SET[k] && !SET[k].round_only).length;
    return `<h2>Round ${ri + 1}</h2><label class="field"><span>Round name</span><small>Shown on the big screen at the top.</small>
      <input data-bind="round-title" value="${esc(r.title)}" maxlength="60"></label>
      ${kindCard(ri)}
      <details class="more" ${own ? "open" : ""}><summary>Rules for this round${own ? ` (${own} changed)` : " (optional)"}</summary>
      <div class="sub">Change a rule for this round only, for example more points or a shorter countdown. Everything else follows the Quiz settings.</div>
      ${settingGroups(ri)}</details>
      <div class="row3"><button class="btn" data-act="rmove" data-d="-1" ${ri === 0 ? "disabled" : ""}>&#8593; Move up</button>
      <button class="btn" data-act="rmove" data-d="1" ${ri === st.quiz.rounds.length - 1 ? "disabled" : ""}>&#8595; Move down</button>
      ${st.armed === "rdel" ? `<button class="btn confirm" data-act="rdel">Tap again: delete round and ${r.questions.length} questions</button>`
        : `<button class="btn ghost" data-act="arm" data-key="rdel" ${st.quiz.rounds.length < 2 ? "disabled" : ""}>Delete round</button>`}</div>`;
  }

  function questionForm() {
    const q = selQ(), k = kindOf(q), [ri, qi] = st.sel, colors = answerColors();
    const tile = (v, title, sub) => `<button class="tile ${k === v ? "on" : ""}" data-act="kind" data-v="${v}"><b>${title}</b><span>${sub}</span></button>`;
    let h = `<div class="qhead"><h2>Round ${ri + 1} &middot; Question ${qi + 1}</h2>
      <span class="qbtns"><button class="sbtn" data-act="qmove" data-d="-1" title="Move up">&#8593;</button><button class="sbtn" data-act="qmove" data-d="1" title="Move down">&#8595;</button>
      <button class="sbtn" data-act="qdup">Copy</button>${st.armed === "qdel" ? '<button class="sbtn confirm" data-act="qdel">Tap again to delete</button>' : '<button class="sbtn ghost" data-act="arm" data-key="qdel">Delete</button>'}</span></div>
      <div class="field"><span>What kind of question?</span></div>
      <div class="tiles">${tile("buzz", "&#9889; Buzz-in", "First to buzz answers out loud")}${tile("choice", "Multiple choice", "A B C D with the side buttons")}
      ${tile("media", "&#127912; Picture / sound", "Show a picture or play a clip")}${tile("truefalse", "True / false", "Two side buttons")}
      ${tile("number", "Closest number", "A-D are ranges; next to the right one also scores")}${tile("picture_reveal", "&#9638; Picture reveal", "Gets clearer; buzz early for more points")}</div>`;
    if (k === "media") {
      h += `<div class="field"><span>How do players answer?</span></div><div class="seg big">
        <button class="sbtn ${q.type === "buzz" ? "primary" : ""}" data-act="mtype" data-v="buzz">Buzz in and say it</button>
        <button class="sbtn ${q.type === "choice" ? "primary" : ""}" data-act="mtype" data-v="choice">Pick A, B, C or D</button></div>` + mediaBlock(q);
    }
    h += `<label class="field"><span>The question</span><small>Shown big on the screen.${k === "media" ? " Optional when there is a picture or sound." : ""}</small>
      <textarea data-bind="text" maxlength="300" placeholder="Type the question here">${esc(q.text)}</textarea></label>`;
    if (q.type === "buzz") {
      h += `<label class="field"><span>The answer</span><small>The host sees it on the phone; the screen shows it after the reveal.</small>
        <input data-bind="answer" value="${esc(q.answer || "")}" maxlength="120" placeholder="The right answer"></label>`;
    } else if (q.type === "choice") {
      h += `<div class="field"><span>The answers</span><small>Press "Right?" next to the right answer.</small></div><div class="opts">` +
        q.options.map((o, i) => {
          const L = LETTERS[i], c = (colors[L] || {}).color || "#888";
          return `<div class="optrow ${q.correct === L ? "right" : ""}"><span class="letter" style="background:${esc(c)}">${L}</span>
            <input data-bind="opt" data-i="${i}" value="${esc(o)}" maxlength="80" placeholder="Answer ${L}">
            <button class="pickright ${q.correct === L ? "on" : ""}" data-act="right" data-v="${L}" title="This is the right answer">${q.correct === L ? "&#10003; Right" : "Right?"}</button>
            ${q.options.length > 2 && i === q.options.length - 1 ? `<button class="sbtn ghost" data-act="optdel" title="Remove answer ${L}">&#10005;</button>` : ""}</div>`;
        }).join("") + "</div>" +
        (q.options.length < 4 ? `<button class="btn ghost" data-act="optadd" style="max-width:280px">+ Add answer ${LETTERS[q.options.length]}</button>` : "");
    } else if (q.type === "picture_reveal") {
      h += `<div class="field"><span>The picture</span><small>It starts hard to see and gets clearer every ${esc(eff("reveal_step_s", ri))} s (${esc(eff("reveal_steps", ri))} steps). The screen shows it sharp after the reveal.</small></div>${mediaBlock(q)}
        <label class="field"><span>The answer</span><small>The host sees it on the phone; the screen shows it after the reveal.</small>
        <input data-bind="answer" value="${esc(q.answer || "")}" maxlength="120" placeholder="The right answer"></label>`;
    } else if (q.type === "number") {
      const rs = q.ranges || [], colors2 = answerColors(), auto = !rs.length && eff("number_auto_ranges", ri);
      const idx = isNum(q.answer) && rs.length && !rangeProblem(rs) ? rangeIndex(rs, q.answer) : -1;
      const val = v => (v == null ? "" : esc(v));
      h += `<label class="field"><span>The right number</span><small>The screen shows it big after the reveal.</small>
        <input data-bind="numanswer" type="number" step="any" inputmode="decimal" value="${isNum(q.answer) ? esc(q.answer) : ""}" placeholder="For example 146"></label>
        <div class="field"><span>The ranges (A-D)</span><small>Lowest first. Empty "from" on the first = "… or less"; empty "to" on the last = "… or more".
        A range next to the right one scores ${esc(eff("number_near_points_pct", ri))} % (change it in Quiz settings).</small></div><div class="opts">` +
        rs.map((r, i) => {
          const L = LETTERS[i], c = (colors2[L] || {}).color || "#888";
          return `<div class="optrow rangerow ${idx === i ? "right" : ""}"><span class="letter" style="background:${esc(c)}">${L}</span>
            <input data-bind="rfrom" data-i="${i}" type="number" step="any" inputmode="decimal" value="${val(r.from)}" placeholder="${i === 0 ? "no lowest" : "from"}" aria-label="Range ${L} from">
            <span class="dash">to</span>
            <input data-bind="rto" data-i="${i}" type="number" step="any" inputmode="decimal" value="${val(r.to)}" placeholder="${i === rs.length - 1 ? "no highest" : "to"}" aria-label="Range ${L} to">
            <span class="rlabel">${idx === i ? "&#10003; Right" : ""}</span>
            ${rs.length > 2 && i === rs.length - 1 ? `<button class="sbtn ghost" data-act="rangedel" title="Remove range ${L}">&#10005;</button>` : '<span class="rph"></span>'}</div>`;
        }).join("") + "</div>" +
        `<div class="row2" style="max-width:560px">${rs.length < 4 ? `<button class="btn ghost" data-act="rangeadd">+ Add range ${LETTERS[rs.length]}</button>` : ""}
          <button class="btn" data-act="mkranges" ${isNum(q.answer) ? "" : "disabled"}>Make ranges</button></div>
        <small class="sub">${auto ? "No ranges yet: the hub makes them when the question starts (Quiz settings). " : ""}"Make ranges" makes 4 even ranges around the right number, with the right range in a random place.</small>`;
    } else if (q.type === "truefalse") {
      h += `<div class="field"><span>The right answer is</span><small>TRUE = button ${esc(eff("true_button", ri))}, FALSE = button ${esc(eff("false_button", ri))} (change it in Quiz settings).</small></div>
        <div class="row2 tf"><button class="btn big ${q.correct === true ? "ok" : ""}" data-act="tf" data-v="1">${q.correct === true ? "&#10003; " : ""}TRUE</button>
        <button class="btn big ${q.correct === false ? "ok" : ""}" data-act="tf" data-v="0">${q.correct === false ? "&#10003; " : ""}FALSE</button></div>`;
    }
    if (k !== "media" && q.type !== "picture_reveal") {
      h += `<details class="more" ${q.picture || q.sound ? "open" : ""}><summary>Add a picture or sound (optional)</summary>${mediaBlock(q)}</details>`;
    }
    const kind = eff("round_kind", ri);
    if (isWager(q, ri)) {
      h += `<label class="field"><span>Category (final wager)</span><small>Shown while the players bet, before the question. Empty = the round name (${esc(st.quiz.rounds[ri].title)}).</small>
        <input data-bind="category" value="${esc(q.category || "")}" maxlength="40" placeholder="${esc(st.quiz.rounds[ri].title)}"></label>`;
    } else if (kind === "wager") {
      h += `<div class="card sub">This round is a final wager, but only A-D questions take bets. This one plays as a normal question.</div>`;
    }
    if (kind === "speed") {
      h += `<label class="field"><span>Note for the host</span><small>Only the host sees this (e.g. "also accept ...").</small>
        <input data-bind="notes" value="${esc(q.notes || "")}" maxlength="200"></label>
        <div class="card sub">Speed round: every question has ${esc(eff("speed_question_s", ri))} s and is worth ${esc(eff("speed_points", ri))} points (change it in the round's panel).</div>`;
      return h;
    }
    if (kind === "lightning" && isLightning(q, ri)) {
      h += `<label class="field"><span>Note for the host</span><small>Only the host sees this (e.g. "also accept ...").</small>
        <input data-bind="notes" value="${esc(q.notes || "")}" maxlength="200"></label>
        <div class="card sub">Lightning bonus: one player answers, ${esc(eff("lightning_time_s", ri))} s per question${q.type === "buzz" ? " (out loud; the host judges)" : ""}. The pot counts, not points (change it in the round's panel).</div>`;
      return h;
    }
    if (kind === "lightning") {
      h += `<div class="card sub">This round is a lightning bonus, but a picture reveal can't be played by one player. This one plays as usual for everyone.</div>`;
    }
    if (kind === "elimination") {
      h += `<div class="card sub">Elimination round: a wrong answer costs a life${eff("lose_life_on", ri) === "wrong_or_no_answer" && takesBets(q) ? " (no answer too)" : ""}. Everyone starts with ${esc(eff("lives", ri))}.</div>`;
    }
    const buzzy = q.type === "buzz" || q.type === "picture_reveal";
    const tKey = buzzy ? "buzz_time_limit_s" : q.type === "truefalse" ? "truefalse_time_s" : "choice_time_s";
    const pKind = eff(q.type === "number" ? "number_points" : "choice_points", ri);
    const pDef = q.type === "buzz" ? eff("buzz_points", ri) : q.type === "picture_reveal" ? eff("reveal_points_max", ri)
      : pKind === "fixed" ? eff("choice_fixed_points", ri) : eff("choice_points_max", ri);
    const tDef = eff(tKey, ri);
    h += `<label class="field"><span>Note for the host</span><small>Only the host sees this (e.g. "also accept ...").</small>
      <input data-bind="notes" value="${esc(q.notes || "")}" maxlength="200"></label>
      <div class="row2">${isWager(q, ri) ? '<div class="field"><span>Points</span><small>In a final wager the points are the bets.</small></div>'
        : `<label class="field"><span>Points</span><small>Empty = quiz setting (${esc(pDef)}).</small>
        <input data-bind="points" type="number" min="0" inputmode="numeric" value="${q.points == null ? "" : esc(q.points)}" placeholder="${esc(pDef)}"></label>`}
      <label class="field"><span>${buzzy ? "Time to buzz in (seconds)" : "Answer time (seconds)"}</span><small>Empty = quiz setting (${tDef ? esc(tDef) + " s" : "no limit"}).</small>
        <input data-bind="time" type="number" min="0" inputmode="numeric" value="${q.time == null ? "" : esc(q.time)}" placeholder="${tDef ? esc(tDef) : "no limit"}"></label></div>`;
    return h;
  }

  function mediaBlock(q) {
    const pic = q.picture ? `<div class="media"><img src="${esc(mediaUrl(q.picture))}" alt=""><span class="mname">${esc(q.picture.replace("media/", ""))}</span>
        <button class="sbtn ghost" data-act="mdel" data-v="picture">Remove</button></div>`
      : `<label class="btn"><input type="file" accept="${D.picture_ext.join(",")}" data-act="mfile" data-v="picture" class="hidden">&#128247; Add a picture</label>`;
    const snd = q.sound ? `<div class="media"><audio controls preload="none" src="${esc(mediaUrl(q.sound))}"></audio><span class="mname">${esc(q.sound.replace("media/", ""))}</span>
        <button class="sbtn ghost" data-act="mdel" data-v="sound">Remove</button></div>`
      : `<label class="btn"><input type="file" accept="${D.sound_ext.join(",")}" data-act="mfile" data-v="sound" class="hidden">&#127925; Add a sound clip</label>`;
    return `<div class="mblock">${pic}${snd}<small class="sub">Pictures: JPG, PNG, GIF, WebP, SVG. Sounds: MP3, OGG, WAV, M4A. A sound plays when the question appears; the host can replay it.</small></div>`;
  }

  function settingsForm() {
    return `<h2>Quiz settings</h2><label class="field"><span>Quiz name</span><input data-bind="title" value="${esc(st.quiz.title)}" maxlength="80"></label>
      <div class="sub">These rules are used for every question unless a round or a question says otherwise. <span class="chg">Changed</span> marks a setting that is not the standard one.</div>` + settingGroups(null);
  }

  // One settings row, for the whole quiz (ri null) or for one round's own rules (ri = round index).
  function settingRow(s, ri) {
    const round = ri != null, own = ownRules(ri) || {}, rAttr = round ? ` data-r="${ri}"` : "";
    const v = eff(s.key, ri);
    const changedMark = round ? s.key in own
      : st.quiz.settings && s.key in st.quiz.settings && st.quiz.settings[s.key] !== s.default;
    let ctl;
    if (s.kind === "bool") ctl = `<button class="switch ${v ? "on" : ""}" data-act="setbool" data-key="${s.key}"${rAttr} role="switch" aria-checked="${v}"><i></i>${v ? "On" : "Off"}</button>`;
    else if (s.kind === "choice") ctl = `<select data-set="${s.key}"${rAttr}>${s.choices.map(c => `<option value="${esc(c.value)}" ${c.value === v ? "selected" : ""}>${esc(c.label)}</option>`).join("")}</select>`;
    else if (s.key === "team_colors") ctl = `<span class="tcolors">${teamList(4).map((t, i) => `<input type="color" data-tcolor="${i}" value="${esc(t.color)}" title="${esc(t.name)}" aria-label="${esc(t.name)}">`).join("")}</span>`;
    else if (s.key === "theme") ctl =`<select data-set="theme">${Object.entries(D.themes).map(([k, t]) => `<option value="${esc(k)}" ${k === v ? "selected" : ""}>${esc(t.name)}</option>`).join("")}</select>`;
    else if (s.kind === "int") ctl = `<input type="number" data-set="${s.key}"${rAttr} value="${esc(v)}" ${s.min != null ? `min="${s.min}"` : ""} ${s.max != null ? `max="${s.max}"` : ""}>`;
    else ctl = `<input data-set="${s.key}"${rAttr} value="${esc(v)}">`;
    const mark = !round ? `<span class="chg">Changed</span> <button class="link" data-act="setreset" data-key="${s.key}">back to standard</button>`
      : s.round_only ? `<span class="chg">Changed</span> <button class="link" data-act="setreset" data-key="${s.key}"${rAttr}>back to standard</button>`
      : `<span class="chg">This round</span> <button class="link" data-act="setreset" data-key="${s.key}"${rAttr}>back to the quiz setting</button>`;
    return `<div class="srow"><div class="sl">${esc(s.label)} ${changedMark ? mark : ""}
      ${s.help ? `<small>${esc(s.help)}</small>` : ""}</div><div class="sc">${ctl}</div></div>`;
  }

  // The kind of round (normal / speed / final wager) and the rules of that kind, at the top of the round's panel.
  const KIND_GROUP = { speed: "Speed round", wager: "Final wager", elimination: "Elimination", lightning: "Lightning bonus" };
  const KIND_INFO = {
    normal: "Questions one at a time; the host moves the show on.",
    elimination: "Everyone starts with lives. A wrong answer costs a life; at 0 a player is out. The last one standing wins (or the most lives left after the round). Points count as usual.",
    lightning: "One player (or team) plays alone: the leader, or the one the host picks. Each right answer doubles the pot; a wrong answer or no answer ends the bonus.",
    speed: "One clock for the whole round. Short questions, fixed points; after each one the answer shows briefly and the next comes by itself. When the clock runs out, the round ends.",
    wager: "Before each A-D question, players see the category and bet points with A-D. Right wins the bet; wrong or no answer loses it. Buzz-in questions play as usual.",
  };
  function kindCard(ri) {
    const kind = eff("round_kind", ri), g = KIND_GROUP[kind];
    const rows = g ? D.settings.filter(s => s.group === g && !(kind === "wager" && s.key === "wager_teams" && !(quizEff("teams") >= 2))) : [];
    return `<div class="card sgroup kindcard"><div class="lbl">Kind of round</div>${settingRow(SET.round_kind, ri)}
      <div class="sub">${esc(KIND_INFO[kind] || "")}</div>${rows.map(s => settingRow(s, ri)).join("")}</div>`;
  }

  // The settings groups, for the whole quiz (ri null) or for one round's own rules (ri = round index).
  function settingGroups(ri) {
    const groups = {}, round = ri != null;
    for (const s of D.settings) if (!(round && s.quiz_only) && !s.round_only) (groups[s.group] = groups[s.group] || []).push(s);
    let h = "";
    for (const [g, list] of Object.entries(groups)) {
      const row = s => settingRow(s, ri);
      const basic = list.filter(s => !s.advanced), adv = list.filter(s => s.advanced);
      h += `<div class="card sgroup"><div class="lbl">${esc(g)}</div>${basic.map(row).join("")}
        ${adv.length ? `<details><summary class="sub">Advanced</summary>${adv.map(row).join("")}</details>` : ""}</div>`;
    }
    return h;
  }

  // ---------------------------------------------------------------- input
  function setSetting(key, value, ri) {
    const s = SET[key];
    if (s.kind === "int") {
      value = parseInt(value, 10);
      if (isNaN(value)) return;
      if (s.min != null) value = Math.max(s.min, value);
      if (s.max != null) value = Math.min(s.max, value);
    }
    if (ri != null) {                    // a round's own rule: stored only while it differs from the quiz setting
      const r = st.quiz.rounds[ri];
      r.settings = r.settings || {};
      if (value === quizEff(key)) delete r.settings[key]; else r.settings[key] = value;
      if (!Object.keys(r.settings).length) delete r.settings;
      return;
    }
    if (value === s.default) delete st.quiz.settings[key]; else st.quiz.settings[key] = value;
  }
  function resetSetting(key, ri) {
    if (ri == null) { delete st.quiz.settings[key]; return; }
    const r = st.quiz.rounds[ri];
    if (r.settings) { delete r.settings[key]; if (!Object.keys(r.settings).length) delete r.settings; }
  }
  const roundOf = el => (el.dataset.r != null && el.dataset.r !== "" ? +el.dataset.r : null);

  app.addEventListener("input", e => {
    const t = e.target, b = t.dataset.bind, q = selQ();
    if (t.dataset.ai) {                  // the AI view: keep the instruction up to date without redrawing (focus stays)
      const k = t.dataset.ai;
      st.ai[k] = k === "count" || k === "rounds" ? +t.value : t.value;
      if (k === "count" && GSBAI.extraCount(st.ai, D.ai)) return render();     // the "x + y = z questions" line
      if (k !== "paste") aiPrompt();
      return;
    }
    if (b === "title") { st.quiz.title = t.value; changed(false); return; }
    if (b === "round-title") { st.quiz.rounds[st.sel[0]].title = t.value; changed(false); return; }
    if (!q || !b) return;
    const numOrNull = v => (String(v).trim() === "" || !isFinite(parseFloat(v)) ? null : parseFloat(v));
    if (b === "opt") q.options[+t.dataset.i] = t.value;
    else if (b === "numanswer") q.answer = numOrNull(t.value);
    else if (b === "rfrom" || b === "rto") q.ranges[+t.dataset.i][b === "rfrom" ? "from" : "to"] = numOrNull(t.value);
    else if (b === "points" || b === "time") { const n = parseInt(t.value, 10); q[b] = t.value === "" || isNaN(n) || n < 0 ? null : n; }
    else q[b] = t.value;
    changed(false);
  });
  app.addEventListener("change", e => {
    const t = e.target;
    if (t.dataset.set) { setSetting(t.dataset.set, t.value, roundOf(t)); changed(true); return; }
    if (t.dataset.tcolor != null) {        // one team color picked: store all four as "#rrggbb,#rrggbb,..."
      const cols = teamList(4).map(x => x.color);
      cols[+t.dataset.tcolor] = t.value.toLowerCase();
      setSetting("team_colors", cols.join(","), null); changed(true); return;
    }
    const act = t.dataset.act, file = t.files && t.files[0];
    if (!file) return;
    if (act === "zipfile") importZipFile(file);
    else if (act === "csvfile") file.arrayBuffer().then(b => importCsvBytes(b, file.name));
    else if (act === "aicsvfile") file.arrayBuffer().then(b => aiCheck(GSBSheet.decode(b), file.name.replace(/\.[^.]+$/, "")));
    else if (act === "mfile") addMedia(t.dataset.v, file);
    t.value = "";
  });
  app.addEventListener("keydown", e => { if (e.key === "Enter" && e.target.id === "pw") login(); });

  function arm(key) {
    st.armed = key; clearTimeout(armTimer);
    armTimer = setTimeout(() => { st.armed = null; redraw(); }, 3000);
    redraw();
  }
  function redraw() { if (st.view === "edit") renderForm(); else render(); }

  app.addEventListener("click", async e => {
    const b = e.target.closest("[data-act]");
    if (!b || b.tagName === "INPUT") return;
    const a = b.dataset.act, q = selQ();
    const was = st.armed;
    if (a !== "arm") { st.armed = null; }
    switch (a) {
      case "login": return login();
      case "home": await save(); st.view = "home"; st.csv = null; await loadList(); return render();
      case "open": return openFromHub(b.dataset.id);
      case "blank": return startFrom(Object.assign(blankQuiz(), { rounds: [{ title: "Round 1", questions: [newQuestion("buzz")] }] }));
      case "tpl": return fromTemplate(b.dataset.id);
      case "arm": return arm(b.dataset.key);
      case "delete":
        if (was !== "del:" + b.dataset.id) return render();
        try { await api("quiz/delete", { id: b.dataset.id }); toast("Moved to the hub's trash folder", true); } catch (err) { toast(err.message); }
        await loadList(); return render();
      case "save": return save();
      case "export": return exportZip();
      case "csv-new": return useCsv(false);
      case "csv-add": return useCsv(true);
      case "ai": return openAi();
      case "ai-back": st.csv = null; st.view = "ai"; return render();
      case "ai-type": {
        const t = b.dataset.v, list = st.ai.types;
        if (list.includes(t)) { if (list.length > 1) list.splice(list.indexOf(t), 1); } else list.push(t);
        return render();
      }
      case "ai-special": {
        const t = b.dataset.v, list = st.ai.specials;
        if (list.includes(t)) list.splice(list.indexOf(t), 1); else list.push(t);
        st.ai.count = Math.max(1, Math.min(st.ai.count, D.ai.max_questions - GSBAI.extraCount(st.ai, D.ai)));
        return render();
      }
      case "ai-copy": {
        const ok = await copyText(GSBAI.buildPrompt(st.ai, D));
        return toast(ok ? "Copied. Paste it into the AI chat." : "Could not copy: select the text and copy it yourself", ok);
      }
      case "ai-fix": {
        const ok = await copyText(GSBAI.fixMessage(st.csv.problems));
        return toast(ok ? "Copied. Paste it into the same AI chat." : "Could not copy. Try again.", ok);
      }
      case "ai-check": {
        const text = ($("#ai-paste") || {}).value || st.ai.paste;
        if (!text.trim()) { st.ai.err = ""; return toast("Paste the AI's answer first"); }
        st.ai.paste = text;
        return aiCheck(text);
      }
      case "ai-make": return aiMake();
      case "sel": {
        const v = b.dataset.sel;
        if (!v) return;
        return select(v === "settings" ? "settings" : v.split(",").map(Number));
      }
      case "stage": st.stage = b.dataset.v; return renderPane();
      case "addq": {
        const ri = +b.dataset.r, prev = st.quiz.rounds[ri].questions.slice(-1)[0];
        const nq = newQuestion(prev ? prev.type : "buzz");
        st.quiz.rounds[ri].questions.push(nq);
        st.sel = [ri, st.quiz.rounds[ri].questions.length - 1]; st.stage = "question";
        changed(true);
        const ta = $("textarea[data-bind=text]"); if (ta) ta.focus();
        return;
      }
      case "addr":
        st.quiz.rounds.push({ title: "Round " + (st.quiz.rounds.length + 1), questions: [newQuestion("buzz")] });
        st.sel = [st.quiz.rounds.length - 1, 0]; return changed(true);
      case "rmove": {
        const ri = st.sel[0], to = ri + +b.dataset.d, R = st.quiz.rounds;
        if (to < 0 || to >= R.length) return;
        [R[ri], R[to]] = [R[to], R[ri]]; st.sel = [to, -1]; return changed(true);
      }
      case "rdel":
        if (was !== "rdel") return renderForm();
        st.quiz.rounds.splice(st.sel[0], 1); st.sel = "settings"; return changed(true);
      case "qmove": {
        const [ri, qi] = st.sel, d = +b.dataset.d, R = st.quiz.rounds, list = R[ri].questions;
        if (qi + d >= 0 && qi + d < list.length) { [list[qi], list[qi + d]] = [list[qi + d], list[qi]]; st.sel = [ri, qi + d]; }
        else if (d < 0 && ri > 0) { R[ri - 1].questions.push(list.splice(qi, 1)[0]); st.sel = [ri - 1, R[ri - 1].questions.length - 1]; }
        else if (d > 0 && ri < R.length - 1) { R[ri + 1].questions.unshift(list.splice(qi, 1)[0]); st.sel = [ri + 1, 0]; }
        return changed(true);
      }
      case "qdup": {
        const [ri, qi] = st.sel, c = clone(q); c.id = newId();
        st.quiz.rounds[ri].questions.splice(qi + 1, 0, c); st.sel = [ri, qi + 1]; return changed(true);
      }
      case "qdel": {
        if (was !== "qdel") return renderForm();
        const [ri, qi] = st.sel, list = st.quiz.rounds[ri].questions;
        list.splice(qi, 1);
        st.sel = list.length ? [ri, Math.min(qi, list.length - 1)] : [ri, -1];
        return changed(true);
      }
      case "kind": return setKind(q, b.dataset.v);
      case "mtype": return setType(q, b.dataset.v);
      case "right": q.correct = b.dataset.v; return changed(true);
      case "tf": q.correct = b.dataset.v === "1"; return changed(true);
      case "optadd": if (q.options.length < 4) q.options.push(""); changed(true); { const i = $(`input[data-bind=opt][data-i="${q.options.length - 1}"]`); if (i) i.focus(); } return;
      case "optdel":
        q.options.pop();
        if (!LETTERS.slice(0, q.options.length).includes(q.correct)) q.correct = "A";
        return changed(true);
      case "mdel": q[b.dataset.v] = null; return changed(true);
      case "mkranges":
        if (!isNum(q.answer)) return toast("Type the right number first");
        q.ranges = makeRanges(q.answer, 4, TEST ? q.id : null); return changed(true);
      case "rangeadd": {
        const rs = q.ranges = q.ranges || [], last = rs[rs.length - 1];
        if (rs.length >= 4) return;
        if (!rs.length) rs.push({ from: null, to: null }, { from: null, to: null });
        else { const from = last && isNum(last.to) ? last.to + 1 : null; if (last && last.to == null && isNum(last.from)) last.to = last.from; rs.push({ from, to: null }); }
        return changed(true);
      }
      case "rangedel": q.ranges.pop(); if (q.ranges.length) q.ranges[q.ranges.length - 1].to = null; return changed(true);
      case "setbool": { const k = b.dataset.key, ri = roundOf(b); setSetting(k, !eff(k, ri), ri); return changed(true); }
      case "setreset": resetSetting(b.dataset.key, roundOf(b)); return changed(true);
    }
  });

  function setType(q, type) {
    if (q.type === type) return;
    if (type === "choice") { q.options = q.options && q.options.length >= 2 ? q.options : ["", "", "", ""]; if (!LETTERS.includes(q.correct)) q.correct = "A"; }
    // the answer is text for buzz / picture reveal and a number for closest number
    if (type === "buzz" || type === "picture_reveal") q.answer = isNum(q.answer) ? fmtNum(q.answer) : q.answer || "";
    if (type === "number") {
      const n = parseFloat(String(q.answer == null ? "" : q.answer).replace(/\s/g, ""));
      q.answer = isFinite(n) ? n : null;
      q.ranges = q.ranges || [];
    }
    if (type === "truefalse") q.correct = typeof q.correct === "boolean" ? q.correct : true;
    q.type = type;
    changed(true);
  }
  function setKind(q, kind) {
    if (kind === "media") { q.kind = "media"; if (q.type !== "buzz" && q.type !== "choice") setType(q, "buzz"); return changed(true); }
    delete q.kind;
    setType(q, kind);
    changed(true);
  }

  async function login() {
    const pw = ($("#pw") || {}).value || "";
    try {
      const r = await fetch("../api/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ password: pw }) });
      const j = await r.json();
      if (!r.ok) throw new Error(j.error || "Log in failed. Check the password.");
      st.loggedIn = true; st.loginErr = ""; await loadList(); render();
    } catch (err) { st.loginErr = err.message; render(); }
  }

  // ---------------------------------------------------------------- headless test actions
  let testDone = false;
  function runTestActions() {
    if (!TEST || testDone || !P.get("act")) return;
    testDone = true;
    const steps = P.get("act").split(";").filter(Boolean);
    let i = 0;
    const next = () => {
      if (i >= steps.length) { document.body.dataset.actsDone = "1"; return; }
      const s = steps[i++], k = s.indexOf(":"), kind = s.slice(0, k), arg = s.slice(k + 1);
      if (kind === "click") { const el = document.querySelector(arg); if (el) el.click(); }
      if (kind === "fill") {
        const j = arg.lastIndexOf("="), el = document.querySelector(arg.slice(0, j));
        if (el) { el.value = arg.slice(j + 1); el.dispatchEvent(new Event(el.tagName === "SELECT" ? "change" : "input", { bubbles: true })); }
      }
      if (kind === "save") save();
      setTimeout(next, 150);
    };
    setTimeout(next, 300);
  }

  // ---------------------------------------------------------------- start
  async function start() {
    if (!OFFLINE) {
      try {
        const w = await (await fetch("../api/whoami", { cache: "no-store" })).json();
        st.loggedIn = !!w.host;
      } catch (e) { st.loggedIn = false; st.loginErr = "Can't reach the hub."; }
      if (st.loggedIn) await loadList();
    }
    if (!st.loggedIn) return render();
    if (TEST && P.get("view") === "ai") {
      for (const k of ["topic", "paste"]) if (P.get("ai" + k)) st.ai[k] = P.get("ai" + k);
      return openAi().then(runTestActions);
    }
    if (P.get("open") && TEST) { await openFromHub(P.get("open")); }
    else if (P.get("tpl") && TEST) { const t = D.templates.find(x => x.id === P.get("tpl")); if (t) openQuiz(clone(t.quiz), null, await templateMedia(t)); }
    if (TEST && P.get("csv")) {
      const buf = await (await fetch(P.get("csv"))).arrayBuffer();
      return importCsvBytes(buf, P.get("csvname") || "quiz-template.csv");
    }
    if (TEST && st.quiz) {
      const s = P.get("sel");
      if (s) st.sel = s === "settings" ? "settings" : s.split(",").map(Number);
      if (P.get("stage")) st.stage = P.get("stage");
    }
    render();
  }
  start();
})();
