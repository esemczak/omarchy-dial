# Surface Dial Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An Omarchy plugin that gives the Surface Dial a radial menu and eight tools.

**Architecture:** `helper/dial.py` owns the hardware and all injected input. `Model.js` is a pure reducer that turns Dial events into state and effects. `Service.qml` connects the two and runs commands; `Wheel.qml` only draws.

**Tech Stack:** Python standard library, QML/Quickshell, plain JS (tests under `node`), bash.

**Spec:** `docs/superpowers/specs/2026-12-26-surface-dial-design.md`

## Global Constraints

- Plugin id `esemczak.dial`; helper runs as `/usr/bin/python3 -I`; no third-party packages, no versioned paths.
- Double-click gap 300 ms with a buzz, holds of 1 s or more do nothing, wheel timeout 5 s, held-button timeout 120 s.
- Tool order: scroll, select, zoom, volume, brightness, undo, windows, media. First run: scroll.
- Never take keyboard focus or block clicks. Never send Ctrl+Z to a terminal. Never log selected text.
- Steps per turn: 360 for scroll and select, 36 for zoom, volume and brightness, all without ticks; 12 with ticks for undo, windows, media and the open wheel.

## Review Focus

1. Dial sleeps while selecting: the mouse button is released (Task 1).
2. Long holds send nothing, and a double-click never also sends a click (Task 1).
3. Nothing gets selected: the clipboard keeps its old content (Task 1).
4. Undo turned with a terminal focused: nothing sent, notice shown (Task 2).
5. Windows turned at the end of the strip, with stacked, floating or other-monitor windows: focus stays put or moves one column (Task 2).

## Protocol (one JSON object per line)

Helper to service: `{"ev":"ready"}`, `{"ev":"gone"}`, `{"ev":"denied","what":"dial"|"uinput"}`, `{"ev":"turn","d":int}`, `{"ev":"click"}`, `{"ev":"double"}`, `{"ev":"copied","lines":int}`, `{"ev":"empty"}`, `{"ev":"released"}`.

Service to helper: `{"cmd":"steps","n":int}`, `{"cmd":"ticks","n":0|1}` (before `steps`), `{"cmd":"instant","n":0|1}`, `{"cmd":"scroll","n":int}`, `{"cmd":"zoom","n":int}`, `{"cmd":"key","name":"undo"|"redo"|"zoom-reset"}`, `{"cmd":"select-start"}`, `{"cmd":"select-scroll","n":int}`, `{"cmd":"select-finish"}`, `{"cmd":"select-cancel"}`.

Positive `d`/`n` is clockwise, which scrolls down and zooms in.

### Task 1: Helper

**Files:** Create `helper/dial.py`, `tests/helper_test.py`.

**Produces:** the protocol above. Classes: `Gestures(emit)` with `press(now)`, `release(now)`, `turn(d)`, `tick(now)`, `reset()`; `Output(write)` with `scroll`, `zoom`, `key`, `button(down)`, `nudge`, `release_all`; `Selection(out, clip, emit)` with `start(now)`, `scroll(n, now)`, `finish()`, `cancel()`, `expire(now)`.

- [ ] Write failing tests: a click waits for a possible second; two quick clicks give one `double`; long holds give nothing; turns between clicks follow the click; `reset` drops everything pending; scroll down is wheel -1; zoom wraps the wheel in Ctrl and releases it; undo and redo key order; select nudges after each step and before release; finish with text copies and reports lines; finish with nothing reports `empty` and does not copy; `cancel` and `expire` at 120 s release without copying; `release_all` lifts everything held.
- [ ] Run `/usr/bin/python3 tests/helper_test.py`; expect failure (no module).
- [ ] Implement. Clear the primary selection at start so old text can never be mistaken for new. Re-find the Dial by name after every loss. Release on stdin end and SIGTERM.
- [ ] Run again; expect all pass. Commit.

### Task 2: Model

**Files:** Create `Model.js`, `tests/model.test.js`.

**Produces:** `TOOLS`, `initial(tool)`, `reduce(state, event)` returning `{state, effects}`, `neighbour(clients, active, direction)` returning an address or `""`, `stepsFor(state)`. State: `{tool, open, index, selecting, connected}`. Events: helper events plus `{"ev":"timeout"}`, `{"ev":"locked","on":bool}`.

- [ ] Write failing tests covering every cell of the spec's Controls table, each tool's turn and click, wrap-around of the wheel highlight, the lock rules, and Review Focus 4 and 5.
- [ ] Run `node tests/model.test.js`; expect failure. Implement. Expect pass. Commit.

### Task 3: Service

**Files:** Create `manifest.json` (`kinds: ["service"]`, `keepLoaded: true`), `Service.qml`, `i18n/en.json`, `dev-install.sh` (from omarchy-battery).

- [ ] Run the helper with restart delays of 1, 2, 5, 15 and 30 s, then stop and notify once. Perform effects. Combine queued volume and brightness turns. Save the tool to `~/.local/state/omarchy/dial.json`.
- [ ] `omarchy plugin validate` passes on a staged copy; after install, the owner tries each tool. Commit.

### Task 4: Wheel

**Files:** Create `Wheel.qml`; modify `Service.qml`.

- [ ] Draw on the focused monitor through `OverlayWindow` with an empty input mask and no keyboard focus, using `Style` and `Color` values. Add the "Selecting…" indicator.
- [ ] Owner reviews it on screen. Commit.

### Task 5: Setup and final check

**Files:** Create `setup.sh`, `udev/70-surface-dial.rules`, `README.md`.

- [ ] `setup.sh` shows the rule, installs it, and reports missing uinput access.
- [ ] Owner checks every tool, sleep and reconnect, shell restart, lock, and a reboot.
