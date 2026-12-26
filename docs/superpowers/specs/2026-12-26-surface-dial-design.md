# Surface Dial for Omarchy: design

Date: 2026-12-26. Status: approved by the owner 2026-12-26;
review corrections added the same day.

"Decided" marks what the owner chose. "Call" marks a choice made by the
author, which the owner can change.

## Intent

Use a Microsoft Surface Dial on Omarchy the way it is used on Windows: hold it,
a radial menu appears in the middle of the screen, pick a tool, and turn the
Dial to use it. It should look and behave like part of Omarchy.

One tool goes beyond Windows. Selecting a long stretch of terminal output now
means clicking, dragging and scrolling at once. The Dial should make that
click, turn, click.

## Goals

- A radial menu, in the current Omarchy theme, on the focused monitor.
- Eight tools that work without setup.
- Continuous selection that ends with the text on the normal clipboard.
- Survives the Dial sleeping, reconnecting, and the shell restarting.
- Installs as one plugin, plus one permission rule.

## Non-goals (first version)

- A settings screen, custom tools, or per-app tool sets.
- Placing the Dial on a touchscreen (on-screen position detection).
- Other knobs, or more than one Dial.
- A bar widget. The installed Station bar gives widgets no access to their
  plugin's service, so nothing may depend on one.
- Publishing. The project stays local until the owner asks.

## Anti-goals

It has failed, even if it works, if it:

- takes keyboard focus from the app in use, or blocks clicks;
- leaves a mouse button or modifier key held down;
- requires membership of the `input` group, or runs anything as root after setup;
- breaks on a routine Python, Node or system update.

## Facts established

- Omarchy on Arch, kernel 7.3, Hyprland, shell in Quickshell. foot 1.28.0 is
  the default terminal. Three monitors.
- The Dial is paired over Bluetooth LE. The kernel's `hid-generic` driver
  creates several input nodes. The useful one is named
  "Surface Dial System Multi Axis" and reports `REL_DIAL`, `BTN_0` (click) and
  `BTN_TOUCH`. Its hidraw descriptor includes rotation resolution and haptic
  controls.
- The nodes disappear when the Dial sleeps, and their numbers change on return.
  Always find it by name, never by number. The HID vendor and product IDs read
  as zero, so rules must match on the name.
- The user can write `/dev/uinput`, but only because of the rule in Steam's
  `steam-devices` package. Setup must check for this access and say so clearly
  if it is missing; the Dial rule does not grant it (call). The user cannot read the Dial's nodes.
- `/usr/bin/python3` is present. `python-evdev` is not.
- Omarchy provides `omarchy audio output volume`, `omarchy brightness display`
  and `omarchy osd`. Hyprland uses the scrolling layout, and Omarchy binds
  Super+Left / Super+Right to `hl.dsp.focus({ direction = "l" | "r" })`.

- Tested live on 2026-12-26: turning in both directions, press and release,
  exclusive use, per-notch haptic ticks at a chosen number of steps per turn,
  and a manual buzz all work.
- Select by holding the button, wheel and pointer nudge, tested with a simulated
  wheel: foot PASS (193 lines, none missing), Brave PASS (112 lines, none
  missing). Claude Code's full-screen view copied only 24 lines, fewer than fit
  on screen, so it did not extend past the view. The cause is not known.
  First version: not supported there, pending the owner's decision.

## Approaches

1. **One self-contained plugin (decided).** The shell plugin draws the wheel
   and runs a small Python helper, standard library only, that reads the Dial
   and sends input. Nothing to compile, no packages. The Dial pauses while the
   shell restarts.
2. **Rust service plus a plugin.** Keeps working when the shell is down, but
   means two installs to keep in step and a build.
3. **Fork surface-dial-linux.** Existing Dial and haptics code, but its menus
   and modes are built on notifications, so much would be replaced.

## How it behaves

### Controls (decided)

| State | Turn | Light press | Full press |
|---|---|---|---|
| Wheel closed | use the current tool | the tool's click action | open the wheel |
| Wheel open | move the highlight, one haptic tick per tool | choose and close | same as click |
| Selecting | scroll and grow or shrink the selection | finish and copy | cancel (call) |

The wheel opens only on a full press, pushed through to the Dial's second step.
A light press, however long, never opens it, and holding does nothing for now
(decided). The Dial reports one button and no depth, so a press is judged by its
length when it ends: under 0.3 s is light, 0.3 to 1 s is full, longer is a hold.
In recordings light presses took 0.14-0.23 s and full ones 0.39-0.78 s. A light
press of 0.3 to 1 s is therefore still mistaken for a full one.

Calls: the Dial buzzes when a full press registers. The
wheel closes with no change after 5 seconds without input. It opens with the
previous tool highlighted and a dot on the one in use, so two full presses
switch between the two latest tools (quick switching decided, method a call). The last tool is remembered across restarts; the
first-run tool is Scroll.

### The wheel

```
                Scroll
     Windows              Select

     Media      ( Zoom )      Zoom

     Undo/Redo            Volume
              Brightness
```

Order is clockwise from the top: Scroll, Select, Zoom, Volume, Brightness,
Undo/Redo, Media, Windows (Windows next to Scroll, decided). Turning clockwise moves clockwise. Each
segment has an icon and a label; the centre names the highlighted tool.
Colours, font and motion come from the shell's own style values, and motion
respects the user's animations setting. The wheel never takes focus and lets
clicks pass through. It appears on the monitor focused when it opened. Final
look is settled with the owner by mockup or screenshot during the build.

### Tools

| Tool | Turn | Click (calls, except where noted) |
|---|---|---|
| Scroll | scroll under the pointer | twice quickly: top of the page (decided); in a terminal, the bottom (call) |
| Select | see below | start / finish (decided) |
| Zoom | app zoom (Ctrl + wheel) under the pointer | reset (Ctrl + 0) (decided) |
| Volume | output volume, Omarchy display | mute (decided) |
| Brightness | focused display, Omarchy display | twice quickly: full, or back (decided) |
| Undo/Redo | left undoes, right redoes | twice quickly: save, never in a terminal (decided) |
| Windows | focus the window to the left / right (decided) | maximise, click again to restore (decided) |
| Media | previous / next track | play/pause (decided) |

Feel (owner's request): Scroll is smooth and precise, with no ticks. Calls:
Scroll and Select read 360 steps per turn and send fine scrolling. Zoom, Volume
and Brightness have no ticks either. Undo/Redo, Windows, Media and the open
wheel tick at 12 per turn, because there each step does one thing.

Calls:

- Undo/Redo sends Ctrl+Z and Ctrl+Shift+Z. **It must send nothing when the
  focused window is a terminal**, because Ctrl+Z suspends the running program.
  It shows a brief notice instead.
- Undo, Windows and Media take one step per clearly felt notch, coarser than
  Scroll, so a small nudge does not skip several.
- Windows is built for the scrolling layout, the owner's default, and matches
  Super+Left / Super+Right. Each move gives one haptic tick. It stops at the
  first and last window and never jumps to another monitor, although the
  layout itself is set to wrap (`scrolling:wrap_focus` is on). Off-screen
  windows slide into view through the layout's own `follow_focus`.
- Fast turns of Volume and Brightness are combined instead of queued.
- While the screen is locked, only Volume, Brightness and Media respond, and
  the wheel does not open.

### Select

1. Click: selection starts at the pointer, and a small "Selecting…" indicator
   stays visible.
2. Turn: the view scrolls and the selection follows; turning back shrinks it.
3. Move the pointer to the end and click: the selection finishes and its text
   goes to the normal clipboard, with a brief confirmation.

A full press cancels: the selection ends and the clipboard is untouched.

How: a virtual pointer holds the left button while wheel steps are sent. In
foot, scrolling keeps a selection but extends it only when the pointer enters a
different character cell. So after each step, and once more before release, move
the pointer across a cell boundary and back, as separate events. Pointer
sensitivity and monitor scale affect how far that is.
If that is unreliable, finish with the app's own extend action (right button in
foot, Shift+click elsewhere). In foot the start must then be a drag of at least
one cell, because a plain click leaves nothing to extend. The highlight catches
up only at the end, which is acceptable.

Copying: foot puts mouse selections in the primary clipboard, which the owner's
config does not paste from. On finish, copy the new primary selection to the
normal clipboard. If no new selection arrived, say "Nothing selected" and
change nothing; never copy stale text. The plugin itself never logs or saves
selected text. It is a normal copy, so Omarchy's clipboard history keeps it like
any other (call).

Scope: foot's normal scrollback, the browser, and GUI editors. Full-screen
terminal programs that handle the mouse themselves (tmux, vim, less) are out
of scope. Claude Code's full-screen view, which the owner uses, is included in
the first test; whether to support it is decided with the owner from the result.
In foot, a selection is lost if its start falls off the scrollback.

Safety: release everything held if the Dial disconnects, the helper or shell
stops, the screen locks, or 2 minutes pass without Dial input (call).

## Parts

- **Service (QML):** always loaded. Owns state (current tool, wheel, selecting),
  runs and restarts the helper, and runs Omarchy commands for volume,
  brightness, windows and media.
- **Wheel (QML):** draws the state it is given, and nothing else.
- **Helper (Python, run as `/usr/bin/python3`):** finds the Dial, takes it
  exclusively so the desktop does not also react, reports turn, press and
  release, drives haptics, and sends scroll, key and button events through
  uinput. It exchanges one JSON message per line with the service and exits,
  releasing everything, when its input closes.
- **Permission rule:** a udev rule, matching only devices whose name starts with
  "Surface Dial" (hidraw through its parent's name),
  that gives the logged-in user access to its input and hidraw nodes through
  `uaccess`. It must sort before systemd's `73-seat-late.rules`. A setup script
  installs it, showing the rule first. The owner approves the password prompt.

Plugin id: `esemczak.dial`. Source: `~/Work/omarchy-dial` (calls).

## When things go wrong

- Dial asleep or absent: wait quietly and pick it up when it returns.
- No permission: one notification that names the setup script, not a repeat.
- Haptics fail: carry on without them.
- Helper crashes: restart with increasing delays, then stop and notify once.

## Order of work

1. **Install the permission rule, then prove the risky parts with throwaway
   tests, with the owner present:** live turn and click events, haptics, and
   Select in foot, the browser and Claude Code's full-screen view. If
   Select fails both ways, stop and return to the owner.
2. Helper, with automated tests using recorded events instead of a real Dial.
3. Service and tools.
4. Wheel, reviewed by the owner on screen.
5. Setup script for the rule, README, and a check by the owner of every tool, sleep and
   reconnect, shell restart, and a reboot.

## Left to the builder

Message format, haptic report bytes, exact sensitivities (tuned with the
owner), how terminals and the lock state are detected, file layout, and test
tools. Follow the omarchy-make-plugin guide, including plain-text display and
an `i18n/en.json` catalog; English only for the first version.
