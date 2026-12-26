// Pure state for the Dial: events in, new state and effects out. No QML here,
// so tests can run it under node.

var TOOLS = ["scroll", "select", "zoom", "volume", "brightness", "undo", "media", "windows"]
// Steps per turn. Only coarse steps, where each one does one thing, can be felt.
var SMOOTH_STEPS = 360
var FINE_STEPS = 36
var COARSE_STEPS = 12
var SMOOTH_TOOLS = ["scroll", "select"]
var COARSE_TOOLS = ["undo", "windows", "media"]
var LOCKED_TOOLS = ["volume", "brightness", "media"]
var LEVEL_STEP = 2
// Used as well as Hyprland's "terminal" tag, in case tags are missing.
var TERMINAL_CLASS = /foot|alacritty|kitty|ghostty|wezterm|terminal|konsole|xterm|tmux/i

function initial(tool, previous) {
  if (TOOLS.indexOf(tool) < 0) tool = "scroll"
  if (TOOLS.indexOf(previous) < 0 || previous === tool) previous = tool === "scroll" ? "windows" : "scroll"
  return { tool: tool, previous: previous, open: false, index: 0, selecting: false, connected: false, locked: false }
}

function stepsFor(state) {
  if (state.open || COARSE_TOOLS.indexOf(state.tool) >= 0) return COARSE_STEPS
  return SMOOTH_TOOLS.indexOf(state.tool) >= 0 ? SMOOTH_STEPS : FINE_STEPS
}

function feel(state) {
  var steps = stepsFor(state)
  return [send("ticks", steps === COARSE_STEPS ? 1 : 0), send("steps", steps)]
}

function send(cmd, n) {
  var msg = { cmd: cmd }
  if (n !== undefined) msg.n = n
  return { "do": "send", msg: msg }
}

function turnEffects(state, d) {
  switch (state.tool) {
  case "scroll": return [send("scroll", d)]
  case "select": return [send(state.selecting ? "select-scroll" : "scroll", d)]
  case "zoom": return [send("zoom", d)]
  case "volume": return [{ "do": "volume", n: d * LEVEL_STEP }]
  case "brightness": return [{ "do": "brightness", n: d * LEVEL_STEP }]
  case "undo": return [{ "do": "undo", n: d }]
  case "windows": return [{ "do": "focus", d: d > 0 ? 1 : -1 }]
  case "media": return [{ "do": "media", action: d > 0 ? "next" : "previous" }]
  }
  return []
}

function clickEffects(state, count) {
  switch (state.tool) {
  case "scroll": return count === 2 ? [{ "do": "jump" }] : []
  case "brightness": return count === 2 ? [{ "do": "brightness-toggle" }] : []
  case "undo": return count === 2 ? [{ "do": "save-file" }] : []
  case "zoom": return [{ "do": "send", msg: { cmd: "key", name: "zoom-reset" } }]
  case "volume": return [{ "do": "mute" }]
  case "windows": return [{ "do": "maximise" }]
  case "media": return [{ "do": "media", action: "play-pause" }]
  }
  return []
}

function reduce(before, event) {
  var s = Object.assign({}, before)
  var effects = []
  var allowed = !s.locked || LOCKED_TOOLS.indexOf(s.tool) >= 0

  switch (event.ev) {
  case "ready":
    s.connected = true
    effects = feel(s)
    return { state: s, effects: effects }
  case "gone":
    s.connected = s.open = s.selecting = false
    return { state: s, effects: effects }
  case "released":
    s.selecting = false
    break
  case "copied":
    effects.push({ "do": "notice", key: "copied", n: event.lines })
    break
  case "empty":
    effects.push({ "do": "notice", key: "empty" })
    break
  case "timeout":
    s.open = false
    break
  case "locked":
    s.locked = event.on === true
    if (s.locked) {
      s.open = false
      if (s.selecting) effects.push(send("select-cancel"))
      s.selecting = false
    }
    break
  case "turn":
    if (!event.d) break
    if (s.open) s.index = ((s.index + event.d) % TOOLS.length + TOOLS.length) % TOOLS.length
    else if (allowed) effects = turnEffects(s, event.d)
    break
  case "click":
  case "push":
    if (s.open) {
      s.open = false
      if (TOOLS[s.index] !== s.tool) {
        s.previous = s.tool
        s.tool = TOOLS[s.index]
      }
      effects.push({ "do": "save", tool: s.tool, previous: s.previous })
    } else if (event.ev === "push") {
      if (s.selecting) {
        s.selecting = false
        effects.push(send("select-cancel"))
      } else if (!s.locked) {
        // Start on the previous tool, so pressing again at once switches back.
        s.open = true
        s.index = TOOLS.indexOf(s.previous)
      }
    } else if (allowed && s.tool === "select") {
      effects.push(send(s.selecting ? "select-finish" : "select-start"))
      s.selecting = !s.selecting
    } else if (allowed) {
      effects = clickEffects(s, event.n)
    }
    break
  }

  if (stepsFor(s) !== stepsFor(before)) effects = effects.concat(feel(s))
  return { state: s, effects: effects }
}

// Ctrl+Z suspends the program in a terminal, so anything uncertain counts as no.
function undoAllowed(win) {
  return !!win && !!win.address && Array.isArray(win.tags) && !isTerminal(win)
}

function isTerminal(win) {
  if (!win) return false
  var tags = Array.isArray(win.tags) ? win.tags : []
  for (var i = 0; i < tags.length; i++)
    if (String(tags[i]).replace(/\*$/, "") === "terminal") return true
  return TERMINAL_CLASS.test(String(win["class"] || ""))
}

// Address of the window in the next column to the left (-1) or right (1), or
// "" at the end of the strip.
function neighbour(clients, active, direction) {
  if (!Array.isArray(clients) || !active || !active.at || !active.workspace) return ""
  var best = null
  for (var i = 0; i < clients.length; i++) {
    var c = clients[i]
    if (!c || c.address === active.address || !c.mapped || c.hidden || c.floating) continue
    if (!c.workspace || c.workspace.id !== active.workspace.id) continue
    var gap = (c.at[0] - active.at[0]) * direction
    if (gap <= 1) continue
    var drop = Math.abs(c.at[1] - active.at[1])
    if (!best || gap < best.gap - 1 || (Math.abs(gap - best.gap) <= 1 && drop < best.drop))
      best = { address: c.address, gap: gap, drop: drop }
  }
  return best ? best.address : ""
}

if (typeof module !== "undefined")
  module.exports = { TOOLS: TOOLS, initial: initial, reduce: reduce, neighbour: neighbour, stepsFor: stepsFor, undoAllowed: undoAllowed, isTerminal: isTerminal }
