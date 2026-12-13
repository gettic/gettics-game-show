/* Closest-number questions: the A-D ranges (check, label, make automatically) and reading numbers / ranges typed
   in a spreadsheet. Shared by the editor (editor.js) and the spreadsheet import (sheet.js); also runs in Node
   (tests/test_ranges_parity.py). The hub has the same code in Python (gsb_hub/numranges.py): keep them alike.
   A range is {from, to}, both ends included; only the first may have no lower end ("40 or less") and only the
   last no upper end ("200 or more"). */
"use strict";

(function (root) {
  const isNum = v => typeof v === "number" && isFinite(v);
  // how many decimals a number has, from its shortest form (String(), like Python's repr: 0.001 -> 3, 1e-7 -> 7); more
  // than MAX_DECIMALS can't be used (made ranges would leave the answer in a gap): the editor, the import and the hub
  // refuse it. Same as numranges.py decimals() / too_precise().
  const MAX_DECIMALS = 4;
  function decimals(v) {
    if (!isNum(v) || Number.isInteger(v)) return 0;
    const [mant, exp] = String(Math.abs(v)).split("e");
    return Math.max(0, (mant.split(".")[1] || "").length - (exp ? parseInt(exp, 10) : 0));
  }
  const tooPrecise = v => decimals(v) > MAX_DECIMALS;
  const fmtNum = v => (Number.isInteger(v) ? (Math.abs(v) >= 10000 ? String(v).replace(/\B(?=(\d{3})+(?!\d))/g, " ") : String(v)) : v.toFixed(decimals(v)));
  const tooPreciseMsg = v => `the right number ${fmtNum(v)} has more than ${MAX_DECIMALS} decimals (use at most ${MAX_DECIMALS})`;
  function rangeLabel(r) {
    if (r.from == null) return `${fmtNum(r.to)} or less`;
    if (r.to == null) return `${fmtNum(r.from)} or more`;
    return r.from === r.to ? fmtNum(r.from) : `${fmtNum(r.from)} – ${fmtNum(r.to)}`;
  }
  // sheet = true: the words for the spreadsheet import (no "from" / "to" boxes there)
  function rangeProblem(rs, sheet) {
    if (!Array.isArray(rs) || rs.length < 2 || rs.length > 4) return "fill in 2 to 4 ranges";
    for (let i = 0; i < rs.length; i++) {
      const a = rs[i].from, b = rs[i].to;
      if ((a == null && i !== 0) || (b == null && i !== rs.length - 1) || (a == null && b == null)) {
        return sheet ? "only A can be \"or less\", and only the last range \"or more\"" : "only the first range may leave \"from\" empty, and only the last \"to\"";
      }
      if ((a != null && !isNum(a)) || (b != null && !isNum(b))) return "type only numbers in the ranges";
      if ((a != null && tooPrecise(a)) || (b != null && tooPrecise(b))) return `use at most ${MAX_DECIMALS} decimals in the ranges`;
      if (a != null && b != null && a > b) return "a range's \"from\" is higher than its \"to\"";
      if (i && rs[i - 1].to >= a) return "the ranges overlap or aren't lowest first";
    }
    return null;
  }
  const rangeIndex = (rs, v) => rs.findIndex(r => (r.from == null || v >= r.from) && (r.to == null || v <= r.to));
  // even ranges around the answer; the right range's place comes from the key (question id), so the hub and the editor
  // agree; key null = a random place (the editor's "Make ranges" button). Keep it exactly like numranges.py make().
  // the sums are done in whole units of the answer's last decimal, so no rounding error can leave the answer in a gap
  function makeRanges(answer, count, key) {
    const dec = Math.min(decimals(answer), MAX_DECIMALS), scale = Math.pow(10, dec);
    const u = Math.floor(answer * scale + 0.5), au = Math.floor(Math.abs(answer) * scale + 0.5);
    // the step in whole units: the largest of 1, 2, 2.5, 5 x 10^k units that is at most a fifth of the answer (at least
    // 1 unit; 2.5 x 10^k only when whole). Whole numbers only, no negative powers of ten (Math.pow(10, -4) is off by
    // one bit in some Node versions, which once picked another step than the hub). Same as numranges.py _step_units.
    let s = 1;
    for (let p = 1; 5 * p <= au; p *= 10) {
      for (const c of [p, 2 * p, p >= 10 ? 5 * p / 2 : 0, 5 * p]) if (c && 5 * c <= au) s = c;
    }
    let pos = 0;
    if (key == null) pos = Math.floor(Math.random() * count);
    else { let h = 0; [...String(key)].forEach((c, i) => { h += c.charCodeAt(0) * (i + 1); }); pos = h % count; }
    const start = Math.floor(u / s) * s - pos * s, val = n => (dec ? n / scale : n);
    return [...Array(count).keys()].map(i => ({ from: i === 0 ? null : val(start + i * s), to: i === count - 1 ? null : val(start + (i + 1) * s - 1) }));
  }

  /* A number typed by a person -> number, or null. Spaces and ' between digits are ignored ("12 000").
     Decimals: "3.5" or "3,5". With both "." and ",", the last one is the decimal mark ("1,234.5", "1.234,5").
     One mark followed by exactly 3 digits is a thousands mark ("12,000" = "12.000" = 12000, but "0,125" = 0.125);
     the same mark more than once is always a thousands mark ("1.000.000"). Same as numranges.py parse_number(). */
  function parseNumber(text) {
    if (typeof text === "number") return isNum(text) ? text : null;
    let s = String(text == null ? "" : text).trim().replace(/[\s'’_]/g, "").replace(/^−/, "-");
    if (!/^[-+]?\d[\d.,]*$/.test(s)) return null;
    const neg = s[0] === "-";
    s = s.replace(/^[-+]/, "");
    const dot = s.lastIndexOf("."), com = s.lastIndexOf(",");
    if (dot >= 0 && com >= 0) {
      const dec = dot > com ? "." : ",", th = dec === "." ? "," : ".";
      const [int, frac] = [s.slice(0, s.lastIndexOf(dec)), s.slice(s.lastIndexOf(dec) + 1)];
      if (!/^\d{1,3}([.,]\d{3})*$/.test(int) || int.includes(dec) || !/^\d+$/.test(frac)) return null;
      s = int.split(th).join("") + "." + frac;
    } else if (dot >= 0 || com >= 0) {
      const mark = dot >= 0 ? "." : ",", parts = s.split(mark);
      if (parts.length > 2) {
        if (!/^\d{1,3}$/.test(parts[0]) || parts.slice(1).some(p => !/^\d{3}$/.test(p))) return null;
        s = parts.join("");
      } else if (parts[1].length === 3 && /^[1-9]\d{0,2}$/.test(parts[0])) s = parts.join("");
      else if (/^\d+$/.test(parts[0]) && /^\d+$/.test(parts[1])) s = parts[0] + "." + parts[1];
      else return null;
    }
    const v = parseFloat(s);
    return isNum(v) ? (neg ? -v : v) : null;
  }

  /* A range typed by a person -> {from, to} or null: "10-20", "10 – 20", "10 to 20", "10 til 20", "15" (just 15),
     "40 or less" / "up to 40" / "<= 40" / "40 eller mindre", "200 or more" / "200+" / ">= 200" / "200 eller mere".
     Negative numbers work too ("-10 - -5"). */
  const NUM = "[-+−]?\\d[\\d\\s.,'’]*";
  const LESS_AFTER = new RegExp(`^(${NUM})\\s*(?:or less|or fewer|or lower|or below|and less|and below|and under|eller mindre|eller færre|eller derunder|og derunder|og mindre)$`, "i");
  const LESS_BEFORE = new RegExp(`^(?:≤|<=|=<|up to|at most|max\\.?|maximum|op til|højst|max)\\s*(${NUM})$`, "i");
  const MORE_AFTER = new RegExp(`^(${NUM})\\s*(?:\\+|or more|or higher|or above|and more|and above|and over|and up|eller mere|eller flere|eller derover|og derover|og mere|og op)$`, "i");
  const MORE_BEFORE = new RegExp(`^(?:≥|>=|=>|at least|min\\.?|minimum|mindst|min)\\s*(${NUM})$`, "i");
  const BETWEEN = new RegExp(`^(${NUM}?)\\s*(?:-|–|—|to|til|until)\\s*(${NUM})$`, "i");     // (the first number: as short as possible)
  function parseRange(text) {
    const s = String(text == null ? "" : text).trim().replace(/\s+/g, " ");
    if (!s) return null;
    let m;
    if ((m = LESS_AFTER.exec(s) || LESS_BEFORE.exec(s))) { const v = parseNumber(m[1]); return v == null ? null : { from: null, to: v }; }
    if ((m = MORE_AFTER.exec(s) || MORE_BEFORE.exec(s))) { const v = parseNumber(m[1]); return v == null ? null : { from: v, to: null }; }
    const one = parseNumber(s);
    if (one != null) return { from: one, to: one };
    if ((m = BETWEEN.exec(s))) {
      const a = parseNumber(m[1]), b = parseNumber(m[2]);
      return a == null || b == null ? null : { from: a, to: b };
    }
    return null;
  }

  const api = { isNum, decimals, MAX_DECIMALS, tooPrecise, tooPreciseMsg, fmtNum, rangeLabel, rangeProblem, rangeIndex, makeRanges, parseNumber, parseRange };
  root.GSBRanges = api;
  if (typeof module === "object" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
