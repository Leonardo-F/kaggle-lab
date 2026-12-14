// Cross-check an exported CSV with the unmodified offline simulator, using BigInt.
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const html = fs.readFileSync(path.join(__dirname, "../../src/simulator.html"), "utf8");
const scripts = [...html.matchAll(/<script id="(?:solver|replay)-source">([\s\S]*?)<\/script>/g)];
assert.equal(scripts.length, 2);
const context = vm.createContext({ TextEncoder });
for (const [, source] of scripts) vm.runInContext(source, context);
const { readCSV, importedPuzzle, importedProgram, trace } = context;

function hash(data) {
  return createHash("sha256").update(data).digest("hex");
}

const [puzzles, ...submissions] = process.argv.slice(2);
assert.ok(puzzles && submissions.length, "give the puzzle path and one or more submission paths");
const input = fs.readFileSync(puzzles);
const rows = readCSV(input.toString("utf8"), [
  "id", "starting_values", "targets", "value_limit", "registers",
]);
assert.ok(rows.size > 0);
for (const submission of submissions) {
  const data = fs.readFileSync(submission);
  const answers = readCSV(data.toString("utf8"), ["id", "program"]);
  assert.equal(answers.size, rows.size);
  let total = 0, longest = 0, validated = 0;
  for (const [id, row] of rows) {
    assert.ok(answers.has(id), id);
    const program = importedProgram(answers.get(id).program);
    const steps = trace(importedPuzzle(row), program, true);
    assert.equal(steps.length, program.length, id);
    longest = Math.max(longest, steps.length);
    total += steps.length;
    ++validated;
  }
  console.log(JSON.stringify({
    puzzles: rows.size, validated, score: total, max_steps: longest,
    submission_sha256: hash(data), puzzles_sha256: hash(input),
    simulator_sha256: hash(html),
  }));
}
