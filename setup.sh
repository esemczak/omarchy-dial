#!/bin/bash
# Lets the logged-in user read the Surface Dial. Run once, in a terminal.
set -euo pipefail

src=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/udev/70-surface-dial.rules
dest=/etc/udev/rules.d/70-surface-dial.rules

if cmp -s "$src" "$dest"; then
  echo "The Dial rule is already installed."
else
  echo "This rule will be installed as $dest:"
  echo
  cat "$src"
  echo
  read -rp "Install it? [y/N] " answer
  [[ $answer == [yY] ]] || exit 1
  sudo install -o root -g root -m 0644 "$src" "$dest"
  sudo udevadm control --reload
  echo "Installed. Turn the Dial's Bluetooth off and on, or let it sleep and wake, to apply it."
fi

if [[ ! -w /dev/uinput ]]; then
  echo
  echo "The Dial also needs to send input, and /dev/uinput is not writable for you."
  echo "Omarchy's Steam package (steam-devices) includes a rule that allows it."
  exit 1
fi
