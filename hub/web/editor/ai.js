/* Optional "Make a quiz with AI": builds the copy-paste instruction for any AI chat, and the fix-up message
   when some rows had problems. The column list, example rows and rules come from data.js (the same as the
   spreadsheet template), so the instruction and the import can't drift apart. No network here. */
"use strict";

window.GSBAI = (() => {
  const TYPE_WORDS = { buzz: "buzz", choice: "choice", truefalse: "truefalse" };

  function csvLine(cells) {
    return cells.map(c => {
      const s = String(c == null ? "" : c);
      return /[",\n;]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
    }).join(",");
  }

  /* opts: {topic, count, rounds, types: [...], level (id), language}; D = window.GSB_EDITOR_DATA */
  function buildPrompt(opts, D) {
    const ai = D.ai, cols = D.columns;
    const level = (ai.levels.find(l => l.id === opts.level) || ai.levels[4]).prompt;
    const types = (opts.types && opts.types.length ? opts.types : ["buzz", "choice", "truefalse"]).map(t => TYPE_WORDS[t]);
    const count = Math.max(1, Math.min(+opts.count || 10, ai.max_questions));
    const rounds = Math.max(1, Math.min(+opts.rounds || 1, ai.max_rounds, count));
    const examples = ai.examples.filter(r => types.includes(r[1]));
    return [
      "Write a quiz for a live game show with buzzers. Answer with ONLY a CSV table: no other text and no code block.",
      "The first row must be exactly:",
      csvLine(cols),
      "",
      "Topic: " + (String(opts.topic || "").trim() || "general knowledge"),
      "Players: " + level,
      "Language for questions, answers and round names: " + (opts.language || "English"),
      `Questions: exactly ${count} in total, in ${rounds} round${rounds === 1 ? "" : "s"} (a short round name in "round"; keep the rows of one round together)`,
      "Kinds of questions: " + types.join(", ") + (types.length > 1 ? " (mix them)" : " only"),
      "",
      "Columns:",
      "- type: buzz = players buzz in and answer out loud; choice = multiple choice; truefalse = true or false.",
      "- question: the question.",
      "- answer: buzz only: the right answer in a few words. Empty for choice and truefalse.",
      "- A, B, C, D: choice only: 2 to 4 options, filled from A without gaps.",
      "- correct: choice: the letter of the right option (A-D). truefalse: true or false. buzz: empty.",
      "- points, time, picture, sound: leave empty.",
      '- notes: for the host only. For a picture or sound idea write "Media idea: <what to show or play>".',
      "- Put a field in double quotes if it has a comma; write a double quote inside it as two double quotes.",
      "",
      "Rules:",
      ...ai.rules.map(r => "- " + r),
      "",
      "Example rows (the style, not the topic):",
      csvLine(cols),
      ...examples.map(csvLine),
    ].join("\n");
  }

  function fixMessage(problems) {
    return ["Some rows of the table had problems:",
      ...problems.map(p => (p.row ? `Row ${p.row}: ` : "") + p.msg),
      "",
      "Row 1 is the row with the column names. Send the whole corrected table again: same columns, only the CSV table, no other text."].join("\n");
  }

  return { buildPrompt, fixMessage, csvLine };
})();
