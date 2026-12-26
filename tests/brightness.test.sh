#!/bin/bash
# Runs the brightness toggle against a fake display.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd); tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
export XDG_RUNTIME_DIR=$tmp/run LEVEL=$tmp/level MON=$tmp/mon; mkdir -p "$tmp/bin" "$tmp/run"
printf '#!/bin/bash\ncat "$MON"\n' >"$tmp/bin/omarchy-hyprland-monitor-focused"
cat >"$tmp/bin/omarchy-brightness-display" <<'S'
#!/bin/bash
[[ $1 == --monitor ]] || exit 9
f=$LEVEL.$2
if [[ -n ${3:-} ]]; then echo "${3%\%}" >"$f"; else cat "$f"; fi
S
chmod +x "$tmp/bin/"*; export PATH=$tmp/bin:$PATH
check() { [[ $(cat "$LEVEL.$1") == "$2" ]] || { echo "FAIL $3: $1 is $(cat "$LEVEL.$1"), expected $2"; exit 1; }; }
go() { echo "$1" >"$MON"; bash "$here/../helper/brightness-toggle.sh"; }
echo 40 >"$LEVEL.A"; echo 100 >"$LEVEL.B"
go A; check A 100 "goes to full"
go B; check B 100 "nothing to restore, and A's level is not used"
go A; check A 40 "comes back"
echo 65 >"$LEVEL.A"; go A; go A; check A 65 "remembers the latest level"
rm "$LEVEL.A"; go A && [[ ! -e $LEVEL.A ]] || { echo "FAIL unreadable display"; exit 1; }
echo OK
