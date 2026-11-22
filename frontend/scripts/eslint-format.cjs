// Plain ESLint formatter: the bundled "stylish" one needs util.styleText (Node >= 20.12),
// and this machine runs Node 20.11.
module.exports = function format(results) {
  const lines = [];
  for (const r of results) {
    for (const m of r.messages) {
      lines.push(`${r.filePath}:${m.line}:${m.column} ${m.severity === 2 ? "error" : "warning"} ${m.ruleId ?? ""} ${m.message.split("\n")[0]}`);
    }
  }
  return lines.length ? `${lines.join("\n")}\n${lines.length} problem(s)\n` : "";
};
