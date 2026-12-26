import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import "Model.js" as Model

// Connects the Dial helper to the model, performs its effects and owns the
// wheel. All hardware access and injected input stays in helper/dial.py.
Item {
  id: root

  property var shell: null
  property string omarchyPath: ""

  property var dial: Model.initial("")
  readonly property string helperPath: String(Qt.resolvedUrl("helper/dial.py")).replace(/^file:\/\//, "")

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }

  // ---- remembered tool ----------------------------------------------------

  FileView {
    id: saved
    path: Quickshell.env("HOME") + "/.local/state/omarchy/dial.json"
    blockLoading: true
    printErrors: false
  }

  function loadState() {
    var was = {}
    try { was = JSON.parse(saved.text() || "{}") || {} } catch (e) {}
    return Model.initial(String(was.tool || ""), String(was.previous || ""))
  }

  Component.onCompleted: {
    root.dial = root.loadState()
    helper.running = true
  }

  // ---- events -------------------------------------------------------------

  // Hyprland has no lock event for plugins, so ask before acting on the first
  // input after a pause. Events wait in order for the answer.
  property var waiting: []
  property double lastInput: 0

  function receive(line) {
    var event
    try { event = JSON.parse(line) } catch (e) { return }
    if (!event || typeof event.ev !== "string") return
    if (event.ev === "denied") {
      root.notifyOnce("denied.title", event.what === "uinput" ? "denied.uinput" : "denied.dial")
      return
    }
    var input = event.ev === "turn" || event.ev === "click" || event.ev === "push"
    var now = Date.now()
    if (input && now - root.lastInput > 1000 && !lockCheck.running) {
      root.waiting = [event]
      lockCheck.running = true
    } else if (lockCheck.running) {
      root.waiting = root.waiting.concat([event])
    } else {
      root.apply(event)
    }
    if (input) root.lastInput = now
  }

  Process {
    id: lockCheck
    command: ["omarchy-hyprland-session-locked"]
    onExited: function(code) {
      var events = root.waiting
      root.waiting = []
      root.apply({ ev: "locked", on: code === 0 })
      for (var i = 0; i < events.length; i++) root.apply(events[i])
    }
  }

  function apply(event) {
    var next = Model.reduce(root.dial, event)
    root.dial = next.state
    if (root.dial.open) wheelTimeout.restart()
    else wheelTimeout.stop()
    for (var i = 0; i < next.effects.length; i++) root.perform(next.effects[i])
  }

  Timer {
    id: wheelTimeout
    interval: 5000
    onTriggered: root.apply({ ev: "timeout" })
  }

  // ---- effects ------------------------------------------------------------

  function perform(effect) {
    switch (effect["do"]) {
    case "send":
      if (helper.running) helper.write(JSON.stringify(effect.msg) + "\n")
      break
    case "volume": volume.add(effect.n); break
    case "brightness": brightness.add(effect.n); break
    case "mute": Quickshell.execDetached(["omarchy-audio-output-volume", "mute-toggle"]); break
    case "media": Quickshell.execDetached(["playerctl", effect.action]); break
    case "maximise": Quickshell.execDetached(["hyprctl", "dispatch", "hl.dsp.window.fullscreen({ mode = \"maximized\" })"]); break
    case "focus": windows.ask({ focus: effect.d }); break
    case "undo": windows.ask({ undo: effect.n }); break
    case "jump": windows.ask({ jump: true }); break
    case "save-file": windows.ask({ save: true }); break
    case "brightness-toggle": Quickshell.execDetached(["bash", root.helperPath.replace(/dial\.py$/, "brightness-toggle.sh")]); break
    case "save": saved.setText(JSON.stringify({ tool: effect.tool, previous: effect.previous }) + "\n"); break
    case "notice":
      if (effect.key === "copied")
        root.notice("\u{F018F}", strings.tn("copied", effect.n).arg(Commons.I18n.formatNumber(effect.n)))
      else
        root.notice("\u{F05E7}", strings.t(effect.key))
      break
    }
  }

  // Always pass an icon: without one the display falls back to a muted speaker.
  function notice(icon, text) {
    Quickshell.execDetached(["omarchy-osd", "-i", icon, "-m", text])
  }

  property var notified: ({})
  function notifyOnce(title, body) {
    if (root.notified[body]) return
    root.notified[body] = true
    Quickshell.execDetached(["omarchy-notification-send", strings.t(title), strings.t(body)])
  }

  // Runs one adjustment at a time and adds up turns that arrive meanwhile.
  component Level: Process {
    property int pending: 0
    property var build
    function add(n) { pending = Math.max(-100, Math.min(100, pending + n)); next() }
    function next() {
      if (running || pending === 0) return
      command = build(pending)
      pending = 0
      running = true
    }
    onExited: next()
  }

  Level { id: volume; build: function(n) { return ["omarchy-audio-output-volume", (n > 0 ? "+" : "") + n] } }
  Level { id: brightness; build: function(n) { return ["omarchy-brightness-display", n > 0 ? "+" + n + "%" : -n + "%-"] } }

  // Reads the current windows, then moves focus, jumps, saves or undoes.
  Process {
    id: windows
    property var request: null
    property var queued: null
    command: ["sh", "-c", "printf '[%s,%s]' \"$(hyprctl activewindow -j)\" \"$(hyprctl clients -j)\""]
    function ask(what) {
      if (running) { queued = what; return }
      request = what
      running = true
    }
    stdout: StdioCollector { id: windowsOut }
    onExited: {
      var active = null, clients = []
      try { var both = JSON.parse(windowsOut.text); active = both[0]; clients = both[1] } catch (e) {}
      if (request.focus) {
        var address = Model.neighbour(clients, active, request.focus)
        if (/^0x[0-9a-f]+$/.test(address))
          Quickshell.execDetached(["hyprctl", "dispatch", "hl.dsp.focus({ window = \"address:" + address + "\" })"])
      } else if (request.jump) {
        // A terminal's newest output is at the bottom, so go there instead.
        if (Model.isTerminal(active)) root.perform({ "do": "send", msg: { cmd: "bottom" } })
        else if (active && active.address) root.perform({ "do": "send", msg: { cmd: "key", name: "top" } })
      } else if (request.save) {
        // Ctrl+S freezes a terminal's output.
        if (Model.undoAllowed(active)) root.perform({ "do": "send", msg: { cmd: "key", name: "save" } })
        else if (active && active.address) root.notice("\u{F0193}", strings.t("save.terminal"))
      } else if (request.undo) {
        if (Model.undoAllowed(active)) {
          for (var i = 0; i < Math.min(5, Math.abs(request.undo)); i++)
            root.perform({ "do": "send", msg: { cmd: "key", name: request.undo < 0 ? "undo" : "redo" } })
        } else if (active && active.address) {
          root.notice("\u{F054D}", strings.t("undo.terminal"))
        }
      }
      if (queued) { var again = queued; queued = null; Qt.callLater(function() { windows.ask(again) }) }
    }
  }

  // ---- helper -------------------------------------------------------------

  property int failures: 0
  readonly property var retryDelays: [1000, 2000, 5000, 15000, 30000]

  Process {
    id: helper
    command: ["/usr/bin/python3", "-I", root.helperPath]
    stdinEnabled: true
    stdout: SplitParser { onRead: function(line) { root.receive(line) } }
    stderr: SplitParser { onRead: function(line) { console.warn("esemczak.dial helper: " + line) } }
    onStarted: healthy.restart()
    onExited: function(code) {
      healthy.stop()
      root.waiting = []
      root.apply({ ev: "gone" })
      if (code === 3) return // no uinput access; already reported
      if (root.failures >= root.retryDelays.length) {
        root.notifyOnce("failed.title", "failed.body")
        return
      }
      retry.interval = root.retryDelays[root.failures++]
      retry.start()
    }
  }

  Timer { id: retry; onTriggered: helper.running = true }
  Timer { id: healthy; interval: 60000; onTriggered: root.failures = 0 }

  // ---- display ------------------------------------------------------------

  Wheel {
    open: root.dial.open
    index: root.dial.index
    currentTool: root.dial.tool
    selecting: root.dial.selecting
    tools: Model.TOOLS
    labelFor: function(tool) { return strings.t("tool." + tool) }
    selectingText: strings.t("selecting")
  }
}
