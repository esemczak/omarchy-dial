#!/bin/bash
# Sets the focused display to full, or back to the level it had before.
monitor=$(omarchy-hyprland-monitor-focused) || exit 0
[[ $monitor =~ ^[A-Za-z0-9._-]+$ ]] || exit 0
saved=${XDG_RUNTIME_DIR:?}/esemczak-dial-brightness-$monitor

level=$(omarchy-brightness-display --monitor "$monitor" 2>/dev/null)
[[ $level =~ ^[0-9]+$ ]] || exit 0

target=100
if ((level < 100)); then
  echo "$level" >"$saved"
elif [[ -r $saved ]] && read -r before <"$saved" && [[ $before =~ ^[0-9]+$ ]]; then
  target=$before
fi
omarchy-brightness-display --monitor "$monitor" "$target%"
