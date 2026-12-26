const assert = require("node:assert"), test = require("node:test"), M = require("../Model.js")
const run = (s, ...evs) => evs.reduce((r, e) => { const n = M.reduce(r.state, e); return { state: n.state, effects: r.effects.concat(n.effects) } }, { state: s, effects: [] })
const turn = d => ({ ev: "turn", d }), click = { ev: "click" }, push = { ev: "push" }
const on = tool => ({ ...M.initial(tool), connected: true })
const send = (cmd, n) => ({ do: "send", msg: n === undefined ? { cmd } : { cmd, n } })
const acts = r => r.effects.filter(e => !(e.do === "send" && ["steps", "ticks"].includes(e.msg.cmd)))

test("order and first run", () => {
  assert.deepEqual(M.TOOLS, ["scroll", "select", "zoom", "volume", "brightness", "undo", "media", "windows"])
  assert.equal(M.initial().tool, "scroll"); assert.equal(M.initial("bogus").tool, "scroll"); assert.equal(M.initial("media").tool, "media")
})
test("each tool's turn", () => {
  const t = (tool, d) => acts(run(on(tool), turn(d)))
  assert.deepEqual(t("scroll", 2), [send("scroll", 2)])
  assert.deepEqual(t("select", 1), [send("scroll", 1)], "select scrolls normally before it starts")
  assert.deepEqual(t("zoom", -1), [send("zoom", -1)])
  assert.deepEqual(t("volume", 3), [{ do: "volume", n: 6 }])
  assert.deepEqual(t("brightness", -1), [{ do: "brightness", n: -2 }])
  assert.deepEqual(t("undo", -2), [{ do: "undo", n: -2 }])
  assert.deepEqual(t("windows", 5), [{ do: "focus", d: 1 }]); assert.deepEqual(t("windows", -5), [{ do: "focus", d: -1 }])
  assert.deepEqual(t("media", 4), [{ do: "media", action: "next" }]); assert.deepEqual(t("media", -1), [{ do: "media", action: "previous" }])
})
test("each tool's click", () => {
  const c = tool => acts(run(on(tool), click))
  for (const t of ["scroll", "brightness", "undo"]) assert.deepEqual(c(t), [])
  assert.deepEqual(c("zoom"), [{ do: "send", msg: { cmd: "key", name: "zoom-reset" } }])
  assert.deepEqual(c("volume"), [{ do: "mute" }]); assert.deepEqual(c("windows"), [{ do: "maximise" }])
  assert.deepEqual(c("media"), [{ do: "media", action: "play-pause" }])
})
test("a double light press in scroll jumps; elsewhere each press counts on its own", () => {
  const n = k => ({ ev: "click", n: k })
  assert.deepEqual(acts(run(on("scroll"), n(1))), []); assert.deepEqual(acts(run(on("scroll"), n(1), n(2))), [{ do: "jump" }]); assert.deepEqual(acts(run(on("scroll"), n(3))), [])
  assert.deepEqual(acts(run(on("volume"), n(1), n(2))), [{ do: "mute" }, { do: "mute" }])
  assert.deepEqual(acts(run(on("scroll"), { ev: "locked", on: true }, n(2))), [])
  assert.deepEqual(acts(run(on("scroll"), push, n(2))).filter(e => e.do === "jump"), [], "not when choosing in the wheel")
})
test("terminals are recognised by tag or class", () => {
  assert.ok(M.isTerminal({ address: "0x1", class: "x", tags: ["terminal*"] }) && M.isTerminal({ address: "0x1", class: "kitty", tags: [] }))
  assert.ok(!M.isTerminal({ address: "0x1", class: "brave-browser", tags: [] }) && !M.isTerminal(null))
})
test("wheel opens on the previous tool, wraps, chooses and saves", () => {
  const start = { ...M.initial("scroll", "zoom"), connected: true }
  let r = run(start, push); assert.ok(r.state.open); assert.equal(r.state.index, 2)
  assert.deepEqual(acts(run(r.state, turn(1))), [], "turning in the wheel does nothing else")
  r = run(r.state, turn(-3)); assert.equal(r.state.index, 7); r = run(r.state, turn(2)); assert.equal(r.state.index, 1)
  r = run(r.state, click); assert.equal(r.state.open, false); assert.equal(r.state.tool, "select"); assert.equal(r.state.previous, "scroll"); assert.ok(!r.state.selecting)
  assert.deepEqual(r.effects.filter(e => e.do === "save"), [{ do: "save", tool: "select", previous: "scroll" }])
})
test("two full presses swap the two latest tools, back and forth", () => {
  let s = run(on("scroll"), push, push).state; assert.deepEqual([s.tool, s.previous], ["windows", "scroll"])
  s = run(s, push, click).state; assert.deepEqual([s.tool, s.previous], ["scroll", "windows"])
})
test("choosing the tool already in use keeps the previous one", () => {
  const r = run(on("scroll"), push, turn(1), click); assert.deepEqual([r.state.tool, r.state.previous], ["scroll", "windows"])
})
test("previous is always a different, known tool", () => {
  assert.equal(M.initial("scroll").previous, "windows"); assert.equal(M.initial("windows").previous, "scroll")
  assert.equal(M.initial("zoom", "zoom").previous, "scroll"); assert.equal(M.initial("zoom", "bogus").previous, "scroll"); assert.equal(M.initial("zoom", "media").previous, "media")
})
test("a double light press saves in undo and toggles brightness", () => {
  const twice = t => acts(run(on(t), { ev: "click", n: 1 }, { ev: "click", n: 2 }))
  assert.deepEqual(twice("undo"), [{ do: "save-file" }]); assert.deepEqual(twice("brightness"), [{ do: "brightness-toggle" }])
})
test("timeout closes without a change", () => {
  for (const e of [{ ev: "timeout" }]) { const r = run(on("zoom"), push, turn(3), e); assert.equal(r.state.open, false); assert.equal(r.state.tool, "zoom"); assert.ok(!r.effects.some(x => x.do === "save")) }
})
test("select: start, grow and shrink, finish", () => {
  let r = run(on("select"), click); assert.ok(r.state.selecting); assert.deepEqual(acts(r), [send("select-start")])
  assert.deepEqual(acts(run(r.state, turn(1), turn(-1))), [send("select-scroll", 1), send("select-scroll", -1)])
  r = run(r.state, click); assert.ok(!r.state.selecting); assert.deepEqual(acts(r), [send("select-finish")])
  assert.deepEqual(acts(run(r.state, { ev: "copied", lines: 9 })), [{ do: "notice", key: "copied", n: 9 }])
  assert.deepEqual(acts(run(r.state, { ev: "empty" })), [{ do: "notice", key: "empty" }])
})
test("a full press while selecting cancels and does not open the wheel", () => {
  const r = run(on("select"), click, push); assert.ok(!r.state.selecting && !r.state.open); assert.deepEqual(acts(r).at(-1), send("select-cancel"))
})
test("going away or being released ends selecting and closes the wheel", () => {
  assert.ok(!run(on("select"), click, { ev: "gone" }).state.selecting); assert.ok(!run(on("select"), click, { ev: "released" }).state.selecting)
  const r = run(on("zoom"), push, { ev: "gone" }).state; assert.ok(!r.open && !r.connected)
})
test("locked: only volume, brightness and media", () => {
  const lock = { ev: "locked", on: true }
  for (const t of M.TOOLS) { const n = acts(run(on(t), lock, turn(1))).length; assert.equal(n, ["volume", "brightness", "media"].includes(t) ? 1 : 0, t) }
  assert.ok(!run(on("volume"), lock, push).state.open); assert.ok(!run(on("volume"), push, lock).state.open)
  const r = run(on("select"), click, lock); assert.ok(!r.state.selecting); assert.deepEqual(acts(r).at(-1), send("select-cancel"))
  assert.equal(acts(run(on("scroll"), lock, { ev: "locked", on: false }, turn(1))).length, 1)
})
test("feel follows the tool and the wheel", () => {
  const feel = r => r.effects.filter(e => e.do === "send" && ["ticks", "steps"].includes(e.msg.cmd)).map(e => e.msg.n)
  const ready = tool => feel(run(M.initial(tool), { ev: "ready" }))
  for (const t of ["scroll", "select"]) assert.deepEqual(ready(t), [0, 360], t)
  for (const t of ["zoom", "volume", "brightness"]) assert.deepEqual(ready(t), [0, 36], t)
  for (const t of ["undo", "windows", "media"]) assert.deepEqual(ready(t), [1, 12], t)
  assert.deepEqual(feel(run(on("scroll"), push, { ev: "timeout" })), [1, 12, 0, 360]); assert.deepEqual(feel(run(on("scroll"), turn(1))), [])
})
test("reduce does not modify its input", () => { const s = Object.freeze(on("scroll")); M.reduce(s, push); assert.equal(s.open, false) })
test("hold does nothing in any state", () => {
  const hold = { ev: "hold" }
  for (const s of [on("volume"), run(on("zoom"), push).state, run(on("select"), click).state]) assert.deepEqual(M.reduce(s, hold), { state: s, effects: [] })
})
test("a full press in the wheel chooses too", () => { const r = run(on("scroll"), push, turn(2), push); assert.equal(r.state.open, false); assert.equal(r.state.tool, "select") })
test("undo is allowed only when the window is known and not a terminal", () => {
  assert.ok(M.undoAllowed({ address: "0x1", class: "gimp", tags: [] }))
  for (const w of [null, {}, { address: "0x1", class: "foot", tags: ["terminal*"] }, { address: "0x1", class: "x", tags: ["terminal"] }, { address: "0x1", class: "Alacritty" }]) assert.ok(!M.undoAllowed(w), JSON.stringify(w))
})
const w = (address, x, y = 0, o = {}) => ({ address, at: [x, y], size: [500, 500], workspace: { id: 1 }, mapped: true, hidden: false, floating: false, ...o })
test("neighbour moves one column and stops at the ends", () => {
  const c = [w("a", -600), w("b", 0), w("c", 600), w("d", 1200)], n = (i, d) => M.neighbour(c, c[i], d)
  assert.equal(n(1, 1), "c"); assert.equal(n(1, -1), "a"); assert.equal(n(0, -1), ""); assert.equal(n(3, 1), "")
})
test("neighbour skips stacked, floating, hidden and other-workspace windows", () => {
  const a = w("a", 0), c = [a, w("under", 0, 600), w("float", 300, 0, { floating: true }), w("hid", 400, 0, { hidden: true }), w("other", 500, 0, { workspace: { id: 2 } }), w("low", 600, 600), w("top", 600, 0)]
  assert.equal(M.neighbour(c, a, 1), "top"); assert.equal(M.neighbour(c, c[1], 1), "low"); assert.equal(M.neighbour(c, null, 1), ""); assert.equal(M.neighbour(null, a, 1), "")
})
