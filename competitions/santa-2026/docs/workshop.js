"use strict";

// Classroom examples use small integer labels for DAG nodes. Every emitted
// instruction is replayed with the simulator's BigInt register semantics.
const signs = {"+":"+", "-":"−", "*":"×", "/":"÷"};
const originalPuzzle = {starting:[3, 7], targets:[100, 103, 107], limit:120};

function classroomReplay(puzzle, program) {
  const slots = puzzle.starting.map(BigInt);
  const missing = new Set(puzzle.targets.map(BigInt).filter(value => !slots.includes(value)));
  const rows = [];
  let error = "";
  try {
    if (program.length > 4096) throw new Error("程序超过 4096 步。");
    for (const source of program) {
      const step = rows.length + 1;
      let instruction = source;
      if (typeof source === "string") {
        const match = /^([+*/×÷−-])\s+(\d+)\s+(\d+)\s+(\d+)$/.exec(source);
        if (!match) throw new Error("第 " + step + " 条指令格式有误。每行填一个运算符和三个寄存器编号。");
        const op = ({"×":"*", "÷":"/", "−":"-"})[match[1]] || match[1];
        instruction = [op, ...match.slice(2).map(Number)];
      }
      const row = executeInstruction(slots, instruction, BigInt(puzzle.limit), step, 48);
      rows.push(row);
      missing.delete(row.value);
    }
  } catch (failure) {
    error = failure.message;
  }
  return {rows, missing:[...missing], error, ok:!error && !missing.size};
}

// Follow only the definitions reachable from a requested root. A value under
// construction cannot be its own prerequisite. Initial values have no cost.
function closure(starting, definitions, roots) {
  const known = new Set(starting);
  const visiting = [];
  const order = [];
  function visit(value) {
    if (known.has(value)) return;
    const cycle = visiting.indexOf(value);
    if (cycle >= 0) {
      const path = [...visiting.slice(cycle), value].join(" → ");
      throw new Error("依赖成环：" + path + "。沿这条路找不到能先从初值算出的节点。");
    }
    const edge = definitions[value];
    if (!edge) throw new Error("值 " + value + " 还没有来源。");
    visiting.push(value);
    visit(edge[1]);
    visit(edge[2]);
    visiting.pop();
    known.add(value);
    order.push(value);
  }
  roots.forEach(visit);
  return order;
}

function compileDAG(puzzle, definitions) {
  const order = closure(puzzle.starting, definitions, puzzle.targets);
  const slots = new Map(puzzle.starting.map((value, index) => [value, index]));
  const program = order.map(value => {
    const [op, left, right] = definitions[value];
    if (arithmetic(op, BigInt(left), BigInt(right)) !== BigInt(value)) {
      throw new Error("值 " + value + " 的候选算式不成立。");
    }
    const dest = slots.size;
    const instruction = [op, slots.get(left), slots.get(right), dest];
    slots.set(value, dest);
    return instruction;
  });
  return {order, program, result:classroomReplay(puzzle, program)};
}

function rewireCandidate(direct103, direct107) {
  const definitions = {
    10:["+", 3, 7], 100:["*", 10, 10], 110:["+", 100, 10],
    103:direct103 ? ["+", 100, 3] : ["-", 110, 7],
    107:direct107 ? ["+", 100, 7] : ["-", 110, 3],
  };
  return compileDAG(originalPuzzle, definitions);
}

function scheduledProgram(first, overwriteShared, recover) {
  const addend = first === 103 ? 0 : 1;
  const other = 1 - addend;
  const program = [["+", 0, 1, 2], ["*", 2, 2, 3], ["+", 3, addend, overwriteShared ? 3 : addend]];
  if (overwriteShared && recover) program.push(["*", 2, 2, 3]);
  program.push(["+", 3, other, other]);
  return program;
}

const unionPuzzle = {starting:[1, 2, 3, 5], targets:[31, 33], limit:40};
function unionCandidate(via31, via33, backEdge) {
  const definitions = {
    6:["+", 3, 3], 30:["*", 6, 5], 9:["*", 3, 3], 11:["+", 9, 2],
    4:["+", 2, 2], 16:["*", 4, 4], 32:backEdge ? ["+", 31, 1] : ["+", 16, 16],
    31:via31 ? ["-", 32, 1] : ["+", 30, 1],
    33:via33 ? ["+", 32, 1] : ["*", 11, 3],
  };
  const compiled = compileDAG(unionPuzzle, definitions);
  const [left, right] = unionPuzzle.targets.map(t => closure(unionPuzzle.starting, definitions, [t]));
  return {...compiled, left, right, shared:left.filter(v => right.includes(v))};
}

// Bounded proposal: prepare a missing factor or offset using at most one
// operation on the current dictionary. The proposal never reads past budgets.
function quotientCandidate(starting, limit, q) {
  const puzzle = {starting, targets:[103], limit};
  const slots = new Map(starting.map((value, index) => [value, index]));
  const program = [];
  function emit(op, a, b) {
    const value = Number(arithmetic(op, BigInt(a), BigInt(b)));
    if (value < 1 || value > limit) throw new Error("中间值 " + value + " 超出上限 " + limit + "。");
    if (!slots.has(value)) {
      program.push([op, slots.get(a), slots.get(b), slots.size]);
      slots.set(value, slots.size);
    }
  }
  function prepare(value) {
    if (slots.has(value)) return;
    for (const a of slots.keys()) {
      for (const b of slots.keys()) {
        for (const op of ["+", "-", "*", "/"]) {
          if (op === "/" && a % b !== 0) continue;
          if (arithmetic(op, BigInt(a), BigInt(b)) === BigInt(value)) {
            emit(op, a, b);
            return;
          }
        }
      }
    }
    throw new Error("字典中没有 " + value + "，用当前值做一步也补不出它。这个商的尝试到此结束。");
  }
  let rejection = "";
  try {
    const product = 10 * q;
    if (product > limit) throw new Error("乘积 " + product + " 超出上限 " + limit + "。即使末步减回 103，也无法执行这条路。");
    if (!slots.has(product)) {
      prepare(q);
      emit("*", 10, q);
    }
    const offset = Math.abs(103 - product);
    if (offset) {
      prepare(offset);
      emit(product < 103 ? "+" : "-", product, offset);
    }
  } catch (failure) {
    rejection = failure.message;
  }
  const result = classroomReplay(puzzle, program);
  if (rejection) {
    result.error = rejection;
    result.ok = false;
  }
  return {puzzle, program, result};
}

const pairedStarts = [[9, 10, 13], [3, 9, 10], [3, 9, 10, 13], [9, 10, 13, 90]];
function ablationRows(extra) {
  return pairedStarts.map(starting => {
    const run = q => {
      const {result} = quotientCandidate(starting, 120, q);
      return result.ok ? result.rows.length : null;
    };
    const a = run(10);
    // With an added budget, the treatment really reruns A as well.
    // Never give a failed proposal a score of zero.
    const baseInTreatment = extra ? run(10) : null;
    const b = run(9);
    const valid = [baseInTreatment, b].filter(score => score !== null);
    return {starting, a, b, kept:valid.length ? Math.min(...valid) : null};
  });
}

function firstMoves(puzzle) {
  const reachable = new Set();
  let legal = 0;
  for (let i = 0; i < puzzle.starting.length; i++) {
    for (let j = 0; j < puzzle.starting.length; j++) {
      for (const op of ["+", "-", "*", "/"]) {
        const registers = puzzle.starting.map(BigInt);
        try {
          const row = executeInstruction(registers, [op, i, j, 2], BigInt(puzzle.limit), 1, 48);
          reachable.add(Number(row.value));
          legal++;
        } catch { /* Nonpositive results and inexact quotients are not moves. */ }
      }
    }
  }
  return {legal, values:[...reachable].sort((a,b) => a-b)};
}

function editorPuzzle() {
  const targets = byId("editor-goals").value === "transfer" ? [97, 100, 107] : [100, 103, 107];
  return {starting:[3, 7], targets, limit:Number(byId("editor-limit").value)};
}

function element(tag, content) {
  const node = document.createElement(tag);
  if (content !== undefined) node.textContent = String(content);
  return node;
}
function panel(id, state, headline) {
  const target = byId(id);
  target.dataset.state = state;
  const title = element("p");
  title.append(element("strong", headline));
  target.replaceChildren(title);
  return target;
}
function traceList(target, rows) {
  if (!rows.length) return;
  const list = element("ol");
  const start = Math.max(0, rows.length - 20);
  if (start) {
    target.append(element("p", "已执行 " + rows.length + " 步，下面显示最后 20 步。"));
    list.start = start + 1;
  }
  for (const row of rows.slice(start)) {
    const line = "R" + row.i + "(" + row.left + ") " + signs[row.op] + " R" + row.j +
      "(" + row.right + ") → R" + row.d + " = " + row.value;
    list.append(element("li", line));
  }
  target.append(list);
}
function showReplay(id, puzzle, result, note="") {
  const hit = puzzle.targets.filter(t => !result.missing.includes(BigInt(t)));
  let headline = "合法 · " + result.rows.length + " 步 · 命中 " + hit.length + "/" + puzzle.targets.length;
  if (result.error) headline = "未通过 · " + result.error;
  else if (!result.ok) headline = "算式均可执行，仍缺目标 " + result.missing.join("、") + "。";
  const target = panel(id, result.ok ? "valid" : "error", headline);
  target.append(element("p", "已经命中：" + (hit.join("、") || "无") + "。已执行 " + result.rows.length + " 步。"));
  if (note) target.append(element("p", note));
  traceList(target, result.rows);
}
function table(target, headers, rows) {
  const wrap = element("div");
  wrap.className = "table-wrap";
  wrap.tabIndex = 0;
  wrap.setAttribute("role","region");
  wrap.setAttribute("aria-label",headers.join("、"));
  const grid = element("table"), head = grid.createTHead().insertRow();
  for (const label of headers) {
    const th = element("th", label);
    th.scope = "col";
    head.append(th);
  }
  const body = grid.createTBody();
  for (const values of rows) {
    const row = body.insertRow();
    for (const value of values) {
      const cell = row.insertCell();
      if (value instanceof Node) cell.append(value);
      else cell.textContent = value;
    }
  }
  wrap.append(grid);
  target.append(wrap);
}
function staleOnChange(section, id) {
  byId(section).addEventListener("input", () => {
    panel(id, "pending", "条件或指令已更改。请重新运行，核对这一次的结果。");
  });
}

let prediction = null;
let boundOpened = false;
function showBound() {
  boundOpened = true;
  const {legal, values} = firstMoves(originalPuzzle);
  const directHit = goals.some(goal => values.includes(goal));
  const lower = goals.length + (directHit ? 0 : 1);
  const witness = classroomReplay(originalPuzzle, plans.after);
  const target = panel("bound-result", "valid", "第一步可得到 " + values.join("、") + "。");
  target.append(element("p", "16 种「读左、读右、运算符」组合中有 " + legal + " 种合法。没有一个结果属于原题三个目标，因此至少要先用一步造中间值，再用三步分别命中目标。"));
  if (witness.ok && witness.rows.length === lower) {
    target.append(element("p", "下界 " + lower + " 步，四步共享程序也已回放通过。对这道原题，最短长度就是 " + lower + "。"));
  }
  if (prediction) target.append(element("p", "你记下的预测是“" + prediction + "”。现在可以用这个下界和一份程序检查它。"));
}
function showRewire() {
  const a = byId("edge-103").checked, b = byId("edge-107").checked;
  const {order, result} = rewireCandidate(a,b);
  const readers = [a ? null : "103", b ? null : "107"].filter(Boolean);
  const target = panel("rewire-result", "valid", "回放 " + result.rows.length + " 步 · 110 还有 " + readers.length + " 个目标分支读取。");
  target.append(element("p", readers.length ? "仍要保留 110，依赖它的目标是 " + readers.join("、") + "。" : "110 已从所有目标路径中消失，可以省去生成它的一步。"));
  target.append(element("p", "按实际生成顺序：" + order.join(" → ") + "。三个目标均在回放中出现。"));
}

function showSchedule() {
  const first = Number(byId("schedule-order").value);
  const overwrite = byId("schedule-dest").value === "shared";
  const recover = byId("schedule-repair").checked;
  const program = scheduledProgram(first, overwrite, recover);
  let note = "第一条分支读完初值后覆盖它。100 仍在 R3，可直接供下一条分支读取。";
  if (overwrite) note = recover
    ? "100 已经命中过，但 R3 里是 " + first + "。多执行一次 10 × 10 才能沿原图恢复 100。"
    : "R3 已从 100 变成 " + first + "。最后一条仍读取 R3，于是实际算出 110，漏掉了另一目标。";
  showReplay("schedule-result", originalPuzzle, classroomReplay(originalPuzzle, program), note);
}

function showQuotient() {
  const starts = byId("quotient-start").value.split(",").map(Number);
  const q = Number(byId("quotient-q").value), limit = Number(byId("quotient-limit").value);
  const {puzzle, result} = quotientCandidate(starts, limit, q);
  const p = 10 * q;
  const expression = "本次分解：10 × " + q + (p < 103 ? " + " : " − ") + Math.abs(103 - p) + " = 103。";
  showReplay("quotient-result", puzzle, result, expression);
}

function showUnion() {
  try {
    const choice = unionCandidate(byId("path-31").value === "via", byId("path-33").value === "via", byId("path-32").value === "loop");
    const note = "31 的闭包 {" + choice.left.join(", ") + "}；33 的闭包 {" + choice.right.join(", ") +
      "}。交集 {" + choice.shared.join(", ") + "}，并集 " + choice.order.length + " 个非初值，每个只写一次。";
    showReplay("union-result", unionPuzzle, choice.result, note);
  } catch (error) {
    panel("union-result", "error", error.message).append(element("p", "本组合无法编译。试把 31 接到单独路线，再看 32 的这个定义是否可用。"));
  }
}

function showRepair() {
  const scope = byId("repair-scope").value;
  const budget = Number(byId("repair-budget").value);
  const backEdge = byId("repair-32").value === "loop";
  const options = scope === "both" ? [[true,false],[false,true],[true,true]]
    : [[scope === "31", scope === "33"]];
  const baseline = unionCandidate(false, false, backEdge);
  let best = baseline.result.rows.length;
  const rows = [];
  for (const [left, right] of options.slice(0, budget)) {
    const label = left && right ? "同时换两条" : left ? "只换 31" : "只换 33";
    try {
      const candidate = unionCandidate(left, right, backEdge);
      const length = candidate.result.rows.length;
      if (!candidate.result.ok) throw new Error("回放未通过");
      best = Math.min(best, length);
      rows.push([label, length + " 步", best + " 步"]);
    } catch (error) {
      rows.push([label, error.message, best + " 步"]);
    }
  }
  const target = panel("repair-result", "valid", "起点 " + baseline.result.rows.length + " 步 → 保留 " +
    best + " 步。已试 " + rows.length + "/" + options.length + " 种新组合。");
  table(target, ["尝试","候选回放","迄今最短"],rows);
  const remaining = options.length - rows.length;
  target.append(element("p", remaining ? "预算已用完，还有 " + remaining + " 种组合没有检查。"
    : "这个邻域内的组合都已检查。固定住的路线和候选池以外的算式不在本轮搜索中。"));
}

function showAblation() {
  const extra = byId("budget-mode").value === "extra";
  const rows = ablationRows(extra);
  const paired = rows.filter(row => row.a !== null && row.kept !== null);
  const wins = paired.filter(r => r.kept < r.a).length;
  const ties = paired.filter(r => r.kept === r.a).length;
  const losses = paired.length - wins - ties;
  const total = key => paired.reduce((sum, r) => sum + r[key], 0);
  const right = extra ? "A+B" : "B";
  const target = panel("ablation-result", "valid", "同题配对 " + paired.length + "/" + rows.length +
    " · 改善 " + wins + " · 持平 " + ties + " · 退化 " + losses);
  target.append(element("p", "配对合法题合计：A 用 " + total("a") + " 步，" + right + " 用 " + total("kept") +
    " 步。尝试商的次数：左边 " + rows.length + "，右边 " + rows.length * (extra ? 2 : 1) + "。"));
  function inspect(starting, q, score) {
    const button = element("button", score ?? "失败");
    button.type = "button";
    button.setAttribute("aria-label", "复查初值 " + starting.join("、") + "、商 " + q + " 的程序");
    button.addEventListener("click", () => {
      byId("quotient-start").value = starting.join(",");
      byId("quotient-q").value = q;
      byId("quotient-limit").value = "120";
      showQuotient();
      byId("quotient").scrollIntoView({block:"start"});
      byId("run-quotient").focus({preventScroll:true});
    });
    return button;
  }
  const headers = ["初值", "A", "B 单独", ...(extra ? ["A+B 取短"] : []), "Δ"];
  table(target, headers, rows.map(r => [
    r.starting.join("、"), inspect(r.starting, 10, r.a), inspect(r.starting, 9, r.b),
    ...(extra ? [r.kept ?? "失败"] : []),
    r.a === null || r.kept === null ? "未配对" : signed(r.kept-r.a),
  ]));
  target.append(element("p", extra ? "第二题的 B 仍较长，逐题择优时 A 接住了这次退化。结果受益于多试一条路。"
    : "第二题本来就有 3。B 改用 90 + 13，需要额外做 10 + 3；逐题结果保留了这次退化。"));
}
function signed(delta) { return delta > 0 ? "+" + delta : String(delta); }
function showEvidence() {
  const all = JSON.parse(byId("paired-data").textContent);
  const filter = byId("evidence-filter").value;
  const rows = all.filter(([, a, b]) => filter === "all" || (filter === "loss" ? b > a : b < a));
  const total = i => all.reduce((sum,row) => sum + row[i], 0);
  const wins = all.filter(([,a,b]) => b < a).length;
  const losses = all.filter(([,a,b]) => b > a).length;
  const target = panel("evidence-result", "valid", "显示 " + rows.length + "/" + all.length + " 题。全样本改善 " +
    wins + "、持平 " + (all.length-wins-losses) + "、退化 " + losses + "。");
  target.append(element("p", "全样本对照 " + total(1) + " 步，反查 " + total(2) + " 步。表中是历史记录的指令数。"));
  table(target, ["题号","对照","反查","Δ"], rows.map(([id, a, b]) => [id, a, b, signed(b-a)]));
}

function startWorkshop() {
  const guesses = [...document.querySelectorAll("[data-guess]")];
  guesses.forEach(button => button.addEventListener("click", () => {
    prediction = button.textContent;
    guesses.forEach(item => item.setAttribute("aria-pressed", String(item === button)));
    byId("guess-note").textContent = "已记下“" + prediction + "”。带着这个预测继续回放。";
    if (boundOpened) showBound();
  }));
  for (const id of ["edge-103","edge-107"]) byId(id).addEventListener("change", showRewire);
  byId("run-seed").addEventListener("click", () => {
    const puzzle = {...originalPuzzle, targets:[100]};
    const program = [[byId("seed-first").value, 0, 1, 2], [byId("seed-next").value, 2, 2, 2]];
    showReplay("seed-result", puzzle, classroomReplay(puzzle, program),
      "这一小段只核对 100。回到整题还要生成 103 和 107。");
  });
  byId("run-bound").addEventListener("click", showBound);
  byId("run-schedule").addEventListener("click", showSchedule);
  byId("run-quotient").addEventListener("click", showQuotient);
  byId("run-union").addEventListener("click", showUnion);
  byId("run-repair").addEventListener("click", showRepair);
  byId("run-ablation").addEventListener("click", showAblation);
  byId("evidence-filter").addEventListener("change", showEvidence);
  for (const section of ["seed","schedule","editor","quotient","union","repair","ablation"]) staleOnChange(section, section + "-result");
  for (const name of ["before","after"]) byId("edit-" + name).addEventListener("click", () => {
    byId("program-editor").value = plans[name].map(line => line.join(" ")).join("\n");
    panel("editor-result","pending","已载入指令，保留当前题目条件。按验证键从头执行。");
  });
  byId("run-editor").addEventListener("click", () => {
    const puzzle = editorPuzzle();
    const lines = byId("program-editor").value.split(/\r?\n/).map(s => s.trim()).filter(Boolean);
    showReplay("editor-result", puzzle, classroomReplay(puzzle, lines));
  });
  showRewire();
  showEvidence();
}
startWorkshop();
