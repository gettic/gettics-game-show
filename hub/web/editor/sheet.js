/* Spreadsheet (CSV) import for the quiz editor. Pure functions, no page access: tested by editor/test.html.
   One row per question; columns: round, round kind, type, question, answer, A, B, C, D, correct, points, time,
   picture, sound, category, notes (any order, header names in English or Danish, "," or ";" between columns,
   UTF-8 or Windows text). Closest-number questions use numranges.js (load it first). */
"use strict";

const GSBSheet = (() => {
  // bytes -> text: UTF-8 (with or without BOM); if that's invalid, old Excel's Windows-1252
  function decode(buf) {
    const bytes = new Uint8Array(buf);
    let text;
    try { text = new TextDecoder("utf-8", { fatal: true }).decode(bytes); }
    catch (e) { text = new TextDecoder("windows-1252").decode(bytes); }
    return text.replace(/^﻿/, "");
  }

  function guessDelimiter(text) {
    const first = text.split(/\r?\n/).find(l => l.trim()) || "";
    let inQ = false, comma = 0, semi = 0, tab = 0;
    for (const ch of first) {
      if (ch === '"') inQ = !inQ;
      else if (!inQ && ch === ",") comma++;
      else if (!inQ && ch === ";") semi++;
      else if (!inQ && ch === "\t") tab++;
    }
    if (tab > comma && tab > semi) return "\t";
    return semi > comma ? ";" : ",";
  }

  // RFC 4180-style: quotes, "" inside quotes, line breaks inside quotes
  function parseCSV(text, delimiter) {
    const d = delimiter || guessDelimiter(text);
    const rows = [];
    let row = [], cell = "", i = 0, inQ = false;
    while (i < text.length) {
      const ch = text[i];
      if (inQ) {
        if (ch === '"') {
          if (text[i + 1] === '"') { cell += '"'; i += 2; continue; }
          inQ = false; i++; continue;
        }
        cell += ch; i++; continue;
      }
      if (ch === '"' && cell === "") { inQ = true; i++; continue; }
      if (ch === d) { row.push(cell); cell = ""; i++; continue; }
      if (ch === "\r" || ch === "\n") {
        row.push(cell); rows.push(row); row = []; cell = "";
        i += ch === "\r" && text[i + 1] === "\n" ? 2 : 1;
        continue;
      }
      cell += ch; i++;
    }
    if (cell !== "" || row.length) { row.push(cell); rows.push(row); }
    return { rows, delimiter: d };
  }

  const ALIASES = {
    round: ["round", "runde", "round name", "rundenavn"],
    roundKind: ["round kind", "round_kind", "kind of round", "round type", "rundetype", "runde type", "type af runde"],
    type: ["type", "kind", "question type", "spørgsmålstype"],
    question: ["question", "text", "spørgsmål", "spoergsmaal", "tekst"],
    answer: ["answer", "svar"],
    A: ["a", "answer a", "option a", "svar a"], B: ["b", "answer b", "option b", "svar b"],
    C: ["c", "answer c", "option c", "svar c"], D: ["d", "answer d", "option d", "svar d"],
    correct: ["correct", "right", "right answer", "correct answer", "rigtigt", "rigtigt svar", "korrekt"],
    points: ["points", "point", "score"],
    time: ["time", "seconds", "tid", "sekunder"],
    picture: ["picture", "image", "photo", "billede"],
    sound: ["sound", "audio", "music", "lyd", "musik"],
    category: ["category", "kategori", "wager category"],
    notes: ["notes", "note", "host notes", "noter", "note til vært"],
  };
  const TYPES = {
    buzz: "buzz", "buzz-in": "buzz", buzzer: "buzz", "buzz in": "buzz", open: "buzz",
    choice: "choice", "multiple choice": "choice", mc: "choice", abcd: "choice", "a-d": "choice", quiz: "choice",
    truefalse: "truefalse", "true/false": "truefalse", "true false": "truefalse", tf: "truefalse",
    "sand/falsk": "truefalse", "rigtigt/forkert": "truefalse",
    number: "number", "closest number": "number", closest: "number", "nearest number": "number", "closest_number": "number",
    "closest-number": "number", tal: "number", "nærmeste tal": "number", "naermeste tal": "number",
    "picture reveal": "picture_reveal", picture_reveal: "picture_reveal", "picture-reveal": "picture_reveal",
    reveal: "picture_reveal", "billedafsløring": "picture_reveal", "billed-afsløring": "picture_reveal", "afsløring": "picture_reveal",
    picture: "picture", image: "picture", billede: "picture", sound: "sound", music: "sound", lyd: "sound",
  };
  const KINDS = {
    normal: "normal", regular: "normal", standard: "normal", "normal round": "normal", almindelig: "normal", "almindelig runde": "normal",
    speed: "speed", "speed round": "speed", speedround: "speed", fast: "speed", hurtig: "speed", hurtigrunde: "speed", "hurtig runde": "speed",
    elimination: "elimination", "elimination round": "elimination", knockout: "elimination", "knock-out": "elimination",
    "last one standing": "elimination", udslagning: "elimination", eliminering: "elimination", udslagningsrunde: "elimination",
    lightning: "lightning", "lightning bonus": "lightning", "lightning round": "lightning", lyn: "lightning", lynrunde: "lightning",
    lynbonus: "lightning", "lyn-bonus": "lightning",
    wager: "wager", "final wager": "wager", final: "wager", bet: "wager", betting: "wager", "final bet": "wager", finale: "wager",
    indsats: "wager", satsning: "wager",
  };
  const KIND_WORDS = { normal: "normal", speed: "speed", elimination: "elimination", lightning: "lightning", wager: "wager" };
  const TRUE = ["true", "t", "yes", "y", "1", "ja", "j", "sand", "rigtigt"];
  const FALSE = ["false", "f", "no", "n", "0", "nej", "falsk", "forkert"];

  function headerMap(row) {
    const map = {};
    row.forEach((h, i) => {
      const k = String(h || "").trim().toLowerCase().replace(/\s+/g, " ");
      for (const [col, names] of Object.entries(ALIASES)) if (names.includes(k) && map[col] == null) map[col] = i;
    });
    return map;
  }

  function mediaPath(name) {
    const base = String(name || "").trim().replace(/\\/g, "/").split("/").pop();
    return base ? "media/" + base : null;
  }

  function wholeNumber(v, what, problems, line) {
    const s = String(v || "").trim();
    if (!s) return null;
    if (!/^\d+$/.test(s)) { problems.push({ row: line, msg: `${what} must be a whole number (or empty)` }); return null; }
    return parseInt(s, 10);
  }

  // a closest-number question: the number in "answer", the ranges in A-D (empty = 4 made around the answer)
  function numberQuestion(q, get, opts, problems, line) {
    const R = (typeof window !== "undefined" ? window : globalThis).GSBRanges;
    const raw = get("answer"), ans = R.parseNumber(raw);
    if (!raw) problems.push({ row: line, msg: 'closest number: write the right number in "answer"' });
    else if (ans == null) problems.push({ row: line, msg: `closest number: "${raw}" in "answer" isn't a number (write it like 1969, 12 000 or 3.5)` });
    q.answer = ans;
    q.ranges = [];
    if (ans != null && R.tooPrecise(ans)) { problems.push({ row: line, msg: "closest number: " + R.tooPreciseMsg(ans) }); return; }
    const filled = opts.filter(Boolean).length;
    if (!filled) {
      if (ans == null) return;
      q.ranges = R.makeRanges(ans, 4, q.id);              // made ranges are checked like typed ones below
    } else {
      if (opts.slice(0, filled).some(o => !o)) { problems.push({ row: line, msg: "ranges must be filled from A without gaps (A, B, then C, D)" }); return; }
      if (filled < 2) { problems.push({ row: line, msg: "closest number: fill in 2 to 4 ranges in A-D, or leave A-D empty to make them automatically" }); return; }
      for (let i = 0; i < filled; i++) {
        const r = R.parseRange(opts[i]);
        if (!r) { problems.push({ row: line, msg: `range ${"ABCD"[i]} "${opts[i]}" can't be read: write it like 41-199, 40 or less, 200 or more, or one number` }); return; }
        q.ranges.push(r);
      }
    }
    const bad = R.rangeProblem(q.ranges, true);
    if (bad) problems.push({ row: line, msg: "ranges: " + bad });
    else if (ans != null && R.rangeIndex(q.ranges, ans) < 0) problems.push({ row: line, msg: `the right number ${R.fmtNum(ans)} is in none of the ranges` });
  }

  /* rows (from parseCSV) -> {rounds, problems, count, skipped}. Rows with a problem are left out (and listed).
     A round is the rows in a row with the same round name; its kind (round kind column) comes from its first filled
     cell; a round gets settings {round_kind} unless it is a normal round. */
  function toQuiz(rows, idPrefix) {
    const problems = [];
    let h = rows.findIndex(r => r.some(c => String(c).trim()));
    if (h < 0) return { rounds: [], problems: [{ row: 0, msg: "the file is empty" }], count: 0, skipped: 0 };
    const map = headerMap(rows[h]);
    if (map.question == null) {
      return { rounds: [], count: 0, skipped: 0,
        problems: [{ row: h + 1, msg: "no 'question' column found: the first row must hold the column names (use the template)" }] };
    }
    const rounds = [];
    let count = 0, skipped = 0, n = 0, run = null, title = "";
    const pre = idPrefix || "s";
    for (let i = h + 1; i < rows.length; i++) {
      const r = rows[i], line = i + 1;
      const get = c => (map[c] == null ? "" : String(r[map[c]] == null ? "" : r[map[c]]).trim());
      if (!r.some(c => String(c).trim())) continue;
      const before = problems.length;
      // the round this row belongs to (a blank round name continues the round above)
      title = get("round") || title || "Round 1";
      if (!run || run.title !== title) run = { title, kind: null, round: null };
      const rawKind = get("roundKind").toLowerCase().replace(/\s+/g, " "), kind = rawKind ? KINDS[rawKind] : null;
      if (rawKind && !kind) problems.push({ row: line, msg: `unknown round kind "${get("roundKind")}" (use normal, speed, elimination, lightning or wager)` });
      else if (kind && run.kind && kind !== run.kind) problems.push({ row: line, msg: `round "${title}" is a ${KIND_WORDS[run.kind]} round (set on its first row); one kind per round` });
      else if (kind && !run.kind) run.kind = kind;
      const opts = ["A", "B", "C", "D"].map(get);
      const filled = opts.filter(Boolean).length;
      let rawType = get("type").toLowerCase().replace(/\s+/g, " "), type = TYPES[rawType];
      if (rawType && !type) problems.push({ row: line, msg: `unknown type "${get("type")}" (use buzz, choice, truefalse, number, picture reveal, picture or sound)` });
      if (!rawType) type = filled >= 2 ? "choice" : (TRUE.concat(FALSE).includes(get("correct").toLowerCase()) && get("correct") ? "truefalse" : "buzz");
      const q = { id: `${pre}${++n}`, type: "buzz", text: get("question"), notes: get("notes"),
        picture: mediaPath(get("picture")), sound: mediaPath(get("sound")) };
      if (get("category")) q.category = get("category");
      if (type === "picture" || type === "sound") {
        q.type = filled >= 2 ? "choice" : "buzz";
        q.kind = "media";                           // editor hint: show it as a picture / sound question
        if (type === "picture" && !q.picture) problems.push({ row: line, msg: "picture question without a picture file name" });
        if (type === "sound" && !q.sound) problems.push({ row: line, msg: "sound question without a sound file name" });
      } else if (type) q.type = type;
      if (!q.text && !q.picture && !q.sound) problems.push({ row: line, msg: "the question is empty" });
      const corr = get("correct");
      if (q.type === "buzz") {
        q.answer = get("answer");
      } else if (q.type === "picture_reveal") {
        q.answer = get("answer");
        if (!q.picture) problems.push({ row: line, msg: 'picture reveal needs a picture file name in "picture"' });
      } else if (q.type === "number") {
        numberQuestion(q, get, opts, problems, line);
      } else if (q.type === "choice") {
        const gap = opts.slice(0, filled).some(o => !o);
        if (filled < 2) problems.push({ row: line, msg: "multiple choice needs at least answers A and B" });
        else if (gap) problems.push({ row: line, msg: "answers must be filled from A without gaps (A, B, then C, D)" });
        q.options = opts.slice(0, filled);
        let c = corr.toUpperCase();
        if (c.length !== 1) {                       // the right answer written out instead of its letter
          const k = q.options.findIndex(o => o.toLowerCase() === corr.toLowerCase());
          c = k >= 0 ? "ABCD"[k] : c;
        }
        if (!"ABCD".slice(0, filled).includes(c) || !c) problems.push({ row: line, msg: `"correct" must be one of ${"ABCD".slice(0, filled).split("").join(", ")}` });
        q.correct = c;
      } else if (q.type === "truefalse") {
        const v = corr.toLowerCase();
        if (TRUE.includes(v)) q.correct = true;
        else if (FALSE.includes(v)) q.correct = false;
        else problems.push({ row: line, msg: '"correct" must be true or false' });
      }
      q.points = wholeNumber(get("points"), "points", problems, line);
      q.time = wholeNumber(get("time"), "time", problems, line);
      if (problems.length > before) { skipped++; continue; }
      if (!run.round) { run.round = { title, questions: [], _run: run }; rounds.push(run.round); }
      run.round.questions.push(q);
      count++;
    }
    for (const rnd of rounds) {                     // the kind is known once the whole round is read
      const k = rnd._run.kind;
      delete rnd._run;
      if (k && k !== "normal") rnd.settings = { round_kind: k };
    }
    if (!count && !problems.length) problems.push({ row: h + 2, msg: "no questions below the column names" });
    return { rounds, problems, count, skipped };
  }

  function fromBytes(buf, idPrefix) {
    return fromText(decode(buf), idPrefix);
  }
  function fromText(text, idPrefix) {
    const parsed = parseCSV(text);
    const res = toQuiz(parsed.rows, idPrefix);
    res.delimiter = parsed.delimiter;
    return res;
  }

  /* A table pasted from an AI chat: drop ``` fences, chat text before the column names and after the table.
     Row numbers in the problems list then count from the column-name row (row 1), like in a spreadsheet. */
  function cleanPaste(text) {
    let lines = String(text || "").replace(/^﻿/, "").replace(/\r\n?/g, "\n").split("\n")
      .filter(l => !/^\s*```/.test(l));
    const head = lines.findIndex(l => /[,;\t]/.test(l) && headerMap(parseCSV(l).rows[0] || []).question != null);
    if (head > 0) lines = lines.slice(head);
    while (lines.length && !/[,;\t]/.test(lines[lines.length - 1])) lines.pop();
    return lines.join("\n");
  }

  return { decode, parseCSV, guessDelimiter, toQuiz, fromBytes, fromText, cleanPaste };
})();
