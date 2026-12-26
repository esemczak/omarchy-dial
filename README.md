# omarchy-dial

Use a Microsoft Surface Dial on [Omarchy](https://omarchy.org), with a radial
menu in the middle of the screen and eight tools: scroll, select, zoom, volume,
brightness, undo/redo, media and window switching.

It follows your Omarchy theme, never takes keyboard focus, and uses only what
Omarchy already ships: there is nothing to compile and no packages to install.

## Requirements

- Omarchy with its Quickshell-based shell (plugin support).
- A Surface Dial and Bluetooth.
- Write access to `/dev/uinput`, to send scrolls and shortcuts. The
  `steam-devices` package, installed along with Steam, provides it. Without
  Steam, run `omarchy pkg add steam-devices`, then reboot.

## Install

1. **Pair the Dial.** Take off its base, hold the button by the batteries until
   the light flashes, then add it from Omarchy's Bluetooth panel.
2. **Add the plugin:**

       omarchy plugin add https://github.com/esemczak/omarchy-dial.git --enable

3. **Allow access to the Dial**, once, in a terminal:

       ~/.config/omarchy/plugins/esemczak.dial/setup.sh

   It shows a udev rule and asks before installing it with `sudo`. The rule lets
   the logged-in user read devices whose name starts with "Surface Dial", and
   no other keyboard or mouse. You do not need to join the `input` group.
4. **Reconnect the Dial**: turn its Bluetooth connection off and on, or let it
   sleep, then turn it to wake it.

Press the Dial fully, let go, and the wheel should appear.

To update: `omarchy plugin update esemczak.dial`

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

## Troubleshooting

- **Nothing happens:** check that the Dial is connected, then run `setup.sh`
  again. It says what is missing. If `/dev/uinput` was the problem, run
  `omarchy restart shell` once it is fixed.
- **A light press opens the wheel:** it lasted longer than 0.3 seconds. Tap more
  quickly, or change `PUSH_SECONDS` in `helper/dial.py`.
- **Errors:** `journalctl --user -b | grep esemczak.dial`

## Privacy

Select passes the text you choose through to the clipboard. The plugin does not
store or log it, though Omarchy's clipboard history keeps it like any other copy.
Nothing uses the network.

## Remove

    omarchy plugin disable esemczak.dial
    omarchy plugin remove esemczak.dial
    sudo rm /etc/udev/rules.d/70-surface-dial.rules

## Develop

`helper/dial.py` reads the Dial and sends input, `Model.js` decides what each
event does, `Service.qml` connects them, and `Wheel.qml` draws. The design and
plan are in `docs/`.

`./dev-install.sh` copies this folder into Omarchy's plugin folder and restarts
the shell. Tests:

    /usr/bin/python3 tests/helper_test.py
    node tests/model.test.js
    bash tests/brightness.test.sh

## License

[MIT](LICENSE)

Not affiliated with or endorsed by Microsoft. Surface Dial is a trademark of
Microsoft.
