# Dial

A radial menu and tools for the Microsoft Surface Dial on [Omarchy](https://omarchy.org).

## Install

1. Pair the Dial: take off its base, hold the button by the batteries until the
   light flashes, then add it from Omarchy's Bluetooth panel.
2. From this folder, run `./setup.sh` in a terminal. It shows a permission rule
   and asks before installing it. The rule lets the logged-in user read devices
   named "Surface Dial", and nothing else.
3. Run `./dev-install.sh`, then `omarchy plugin enable esemczak.dial`.
   Installing restarts the Omarchy shell.

Sending scrolls and shortcuts also needs write access to `/dev/uinput`. On
Omarchy that currently comes with the Steam package; `setup.sh` tells you if it
is missing.

## Use

| | Turn | Light press | Full press |
|---|---|---|---|
| Wheel closed | use the current tool | the tool's action | open the wheel |
| Wheel open | move around it | choose | choose |
| Selecting | scroll and extend | finish and copy | cancel |

The Dial does not report how far it is pressed, so presses are told apart by
length: under 0.3 seconds is light, 0.3 to 1 second is full, and longer does
nothing. The open wheel closes by itself after 5 seconds.

**Switch back:** the wheel opens on the tool you used before this one, so two
full presses switch between your two latest tools. A dot marks the one in use.

| Tool | Turn | Light press |
|---|---|---|
| Scroll | scroll under the pointer | twice quickly: top of the page, or back to the prompt in a terminal |
| Select | scroll | start, then finish and copy |
| Zoom | zoom the app under the pointer | reset |
| Volume | output volume | mute |
| Brightness | focused display | twice quickly: full, or back to the level before |
| Undo / Redo | left undoes, right redoes; off in terminals | twice quickly: save (Ctrl+S); off in terminals |
| Media | previous or next track | play or pause |
| Windows | focus the window to the left or right | maximise or restore |

**Select:** point at the start and press, turn to scroll, point at the end and
press again. The text is on the clipboard. It works in foot's normal scrollback
and in browsers. It does not reach past the screen in full-screen terminal
programs such as tmux, vim, less, or Claude Code's full-screen view.

While the screen is locked, only Volume, Brightness and Media respond.

## Remove

    omarchy plugin disable esemczak.dial
    omarchy plugin remove esemczak.dial
    sudo rm /etc/udev/rules.d/70-surface-dial.rules

## Develop

`helper/dial.py` reads the Dial and sends input, `Model.js` decides what each
event does, `Service.qml` connects them, and `Wheel.qml` draws. Tests:

    /usr/bin/python3 tests/helper_test.py
    node tests/model.test.js
    bash tests/brightness.test.sh
