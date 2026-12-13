/* Optional "Make a quiz with AI": builds the copy-paste instruction for any AI chat, and the fix-up message
   when some rows had problems. The column list, example rows, special rounds and rules come from data.js (the same
   as the spreadsheet template and aiquiz.py), so the instruction and the import can't drift apart. No network here. */
"use strict";

window.GSBAI = (() => {
  const TYPE_WORDS = { buzz: "buzz", choice: "choice", truefalse: "truefalse", number: "number" };
  const ORDER = ["buzz", "choice", "truefalse", "number"];

  function csvLine(cells) {
    return cells.map(c => {
      const s = String(c == null ? "" : c);
      return /[",\n;]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
    }).join(",");
  }

  // the chosen special rounds, in the show's order (normal rounds first, final wager last)
  const specialsOf = (opts, ai) => ai.specials.filter(s => (opts.specials || []).includes(s.id));
  const extraCount = (opts, ai) => specialsOf(opts, ai).reduce((a, s) => a + s.count, 0);
  const wagerTypes = (types, ai) => { const t = types.filter(x => ai.ad_types.includes(x)); return t.length ? t : ["choice"]; };

  /* opts: {topic, count, rounds, types: [...], specials: [...], level (id), language}; D = window.GSB_EDITOR_DATA.
     count = questions in the normal rounds; each special round adds its own fixed number. */
  function buildPrompt(opts, D) {
    const ai = D.ai, cols = D.columns;
    const level = (ai.levels.find(l => l.id === opts.level) || ai.levels[4]).prompt;
    const chosen = (opts.types || []).filter(t => ORDER.includes(t));
    const types = ORDER.filter(t => (chosen.length ? chosen : ai.default_types).includes(t)).map(t => TYPE_WORDS[t]);
    const sp = specialsOf(opts, ai), extra = extraCount(opts, ai);
    const count = Math.max(1, Math.min(+opts.count || 10, ai.max_questions - extra));
    const rounds = Math.max(1, Math.min(+opts.rounds || 1, ai.max_rounds, count));
    const hasNumber = types.includes("number");
    const ci = name => cols.indexOf(name);
    // example rows: one normal row per chosen type, one row for the first special round, the final wager row
    const examples = types.map(t => ai.examples[t]);
    const firstSpecial = sp.find(s => s.id !== "wager");
    if (firstSpecial) {
      const r = ai.special_examples[types.find(t => t !== "number") || types[0]].slice();
      r[ci("round")] = firstSpecial.title; r[ci("round kind")] = firstSpecial.id;
      examples.push(r);
    }
    if (sp.some(s => s.id === "wager")) examples.push(ai.wager_examples[wagerTypes(types, ai)[0]]);
    const lines = [
      "Write a quiz for a live game show with buzzers. Answer with ONLY a CSV table: no other text and no code block.",
      "The first row must be exactly:",
      csvLine(cols),
      "",
      "Topic: " + (String(opts.topic || "").trim() || "general knowledge"),
      "Players: " + level,
      "Language for questions, answers, round names" + (sp.some(s => s.id === "wager") ? " and the category" : "") + ": " + (opts.language || "English"),
      `Questions: exactly ${count} in ${rounds} normal round${rounds === 1 ? "" : "s"} (a short round name in "round"; keep the rows of one round together)`,
      "Kinds of questions: " + types.join(", ") + (types.length > 1 ? " (mix them)" : " only"),
    ];
    if (sp.length) {
      lines.push("After the normal rounds, these special rounds in this order (write the word in brackets in \"round kind\" on every row of the round):");
      for (const s of sp) {
        let l = `- ${s.title} (${s.id}): exactly ${s.count} question${s.count === 1 ? "" : "s"}, ${s.prompt}`;
        if (s.id === "wager") l += "; type " + wagerTypes(types, ai).join(" or ");
        lines.push(l);
      }
      lines.push(`In total exactly ${count + extra} rows of questions.`);
    }
    lines.push("",
      "Columns:",
      sp.length ? "- round kind: normal for the normal rounds; the word given above for a special round."
        : "- round kind: normal.",
      "- type: buzz = players buzz in and answer out loud; choice = multiple choice; truefalse = true or false" +
        (hasNumber ? "; number = closest number: players pick the range A-D the right number is in." : "."),
      "- question: the question.",
      "- answer: buzz: the right answer in a few words." + (hasNumber ? " number: the right number only, in digits (like 1969 or 3.5)." : "") +
        " Empty for choice and truefalse.",
      "- A, B, C, D: choice only: 2 to 4 options, filled from A without gaps." + (hasNumber ? " number: leave empty (the ranges are made automatically)." : ""),
      "- correct: choice: the letter of the right option (A-D). truefalse: true or false." + (hasNumber ? " buzz and number: empty." : " buzz: empty."),
      "- points, time, picture, sound: leave empty.",
      sp.some(s => s.id === "wager") ? '- category: the final wager question only: a short category shown while the players bet (like "Space"). Empty on the other rows.'
        : "- category: leave empty.",
      '- notes: for the host only. For a picture or sound idea write "Media idea: <what to show or play>".',
      "- Put a field in double quotes if it has a comma; write a double quote inside it as two double quotes.",
      "",
      "Rules:",
      ...ai.rules.map(r => "- " + r),
      "",
      "Example rows (the style, not the topic):",
      csvLine(cols),
      ...examples.map(csvLine));
    return lines.join("\n");
  }

  function fixMessage(problems) {
    return ["Some rows of the table had problems:",
      ...problems.map(p => (p.row ? `Row ${p.row}: ` : "") + p.msg),
      "",
      "Row 1 is the row with the column names. Send the whole corrected table again: same columns, only the CSV table, no other text."].join("\n");
  }

  return { buildPrompt, fixMessage, csvLine, extraCount };
})();
