"""Surface Dial helper: reads the Dial, sends scroll, keys and selections.

Talks to the shell service with one JSON object per line. Needs only the
standard library. See docs/superpowers/plans for the protocol.
"""
import fcntl
import glob
import json
import os
import select
import signal
import struct
import subprocess
import sys
import time

SYN, KEY, REL = 0, 1, 2
REL_X, REL_Y, REL_DIAL, WHEEL, WHEEL_HI = 0, 1, 7, 8, 11
LEFT, BTN_0 = 0x110, 0x100
CTRL, SHIFT, Z, ZERO = 29, 42, 44, 11
EVENT = struct.Struct("llHHi")

# The Dial does not report how far it is pressed. Measured by hand, light
# presses last about 0.15 s and full ones up to 0.8 s; both count as clicks.
HOLD_SECONDS = 1.0
DOUBLE_SECONDS = 0.3  # from letting go to pressing again
SELECT_TIMEOUT = 120
NUDGE = 60  # far enough to enter another character cell at reduced pointer speed
MAX_STEP = 400
NOTCH = 120  # one wheel notch in the kernel's fine scroll units
NOTCHES_PER_TURN = 36
COMBOS = {"undo": (CTRL, Z), "redo": (CTRL, SHIFT, Z), "zoom-reset": (CTRL, ZERO)}
NUMBER_COMMANDS = ("steps", "ticks", "instant", "scroll", "zoom", "select-scroll")
PLAIN_COMMANDS = ("select-start", "select-finish", "select-cancel")

EVIOCGRAB = 0x40044590
UI_SET_EVBIT, UI_SET_KEYBIT, UI_SET_RELBIT = 0x40045564, 0x40045565, 0x40045566
UI_DEV_SETUP, UI_DEV_CREATE, UI_DEV_DESTROY = 0x405C5503, 0x5501, 0x5502


def hid_feature(number, size):
    return (3 << 30) | (size << 16) | (ord("H") << 8) | number


def settings_report(steps, ticks):
    """Steps per turn, and whether the Dial clicks on each (3) or not (2)."""
    return bytes([1, steps & 0xFF, steps >> 8, 0, 3 if ticks else 2, 0, 0, 0])


class Gestures:
    """Turns presses and turns into click, double and turn events."""

    def __init__(self, emit):
        self.emit = emit
        self.instant = False  # clicks need not wait for a possible second one
        self.reset()

    def reset(self):
        self.pressed_at = None
        self.clicked_at = None  # a click waiting to see if another follows
        self.quiet_until = None  # swallows the second half of an instant click
        self.second = False
        self.turned = 0

    @property
    def waiting(self):
        return self.clicked_at is not None

    def press(self, now):
        self.tick(now)
        if self.quiet_until is not None and now < self.quiet_until:
            return
        self.quiet_until = None
        self.second = self.waiting
        self.clicked_at = None
        self.pressed_at = now

    def release(self, now):
        if self.pressed_at is None:
            return
        length, self.pressed_at = now - self.pressed_at, None
        if length >= HOLD_SECONDS:
            # Holding does nothing, but a first click before it still counts.
            if self.second:
                self._click()
        elif self.second:
            self.turned = 0
            self.emit({"ev": "double"})
        elif self.instant:
            self.quiet_until = now + DOUBLE_SECONDS
            self._click()
        else:
            self.clicked_at = now
        self.second = False

    def tick(self, now):
        if self.waiting and now - self.clicked_at >= DOUBLE_SECONDS - 1e-6:
            self.clicked_at = None
            self._click()

    def _click(self):
        self.emit({"ev": "click"})
        turned, self.turned = self.turned, 0
        if turned:
            self.emit({"ev": "turn", "d": turned})

    def turn(self, amount):
        # Keep a turn behind the click it follows; a double click discards it.
        if self.waiting or self.second:
            self.turned += amount
        else:
            self.emit({"ev": "turn", "d": amount})


class Output:
    """Sends input. write(*events) sends one group of events together."""

    def __init__(self, write):
        self.write = write
        self.held = []
        self.partial = 0

    def _set(self, code, down):
        # Record before pressing and forget only after releasing, so a failure
        # in between can never leave something held that we do not know about.
        if down:
            self.held.append(code)
        self.write((KEY, code, 1 if down else 0))
        if not down and code in self.held:
            self.held.remove(code)

    def _wheel(self, notches):
        self.write((REL, WHEEL, notches), (REL, WHEEL_HI, notches * NOTCH))

    def scroll(self, units):
        """Scrolls down by fine units; whole notches follow for older apps."""
        if self.partial * units < 0:
            self.partial = 0
        self.partial += units
        notches = int(self.partial / NOTCH)
        self.partial -= notches * NOTCH
        events = [(REL, WHEEL_HI, -units)]
        if notches:
            events.append((REL, WHEEL, -notches))
        self.write(*events)

    def zoom(self, n):
        self._set(CTRL, True)
        try:
            self._wheel(n)
        finally:
            self._set(CTRL, False)

    def key(self, name):
        combo = COMBOS.get(name)
        if not combo:
            return
        try:
            for code in combo:
                self._set(code, True)
        finally:
            for code in reversed(combo):
                if code in self.held:
                    try:
                        self._set(code, False)
                    except OSError:
                        pass

    def button(self, down):
        self._set(LEFT, down)

    def nudge(self):
        self.write((REL, REL_X, NUDGE))
        self.write((REL, REL_X, -NUDGE))

    def release_all(self):
        for code in list(reversed(self.held)):
            self._set(code, False)


class Clipboard:
    """Text only passes through; it is never stored or logged."""

    def _run(self, *cmd, text=None):
        # wl-copy stays running to serve the selection, so it must not inherit
        # a pipe that we would then wait on.
        return subprocess.run(cmd, input=text, text=True, timeout=2, stderr=subprocess.DEVNULL,
                              stdout=subprocess.PIPE if cmd[0] == "wl-paste" else subprocess.DEVNULL)

    def clear(self):
        self._run("wl-copy", "--primary", "--clear")

    def read(self):
        for _ in range(10):
            time.sleep(0.05)
            result = self._run("wl-paste", "--primary", "--no-newline", "--type", "text")
            if result.returncode == 0 and result.stdout:
                return result.stdout
        return ""

    def copy(self, text):
        self._run("wl-copy", "--type", "text/plain;charset=utf-8", text=text)


class Selection:
    def __init__(self, out, clip, emit):
        self.out, self.clip, self.emit = out, clip, emit
        self.active = False
        self.last_input = 0
        self.since_nudge = 0

    def start(self, now):
        if self.active:
            return
        # Clearing first means old text can never be mistaken for a new selection.
        self.clip.clear()
        self.active, self.last_input, self.since_nudge = True, now, 0
        self.out.button(True)

    def scroll(self, units, now):
        if not self.active:
            return
        self.last_input = now
        self.out.scroll(units)
        self.since_nudge += abs(units)
        if self.since_nudge >= NOTCH // 3:
            self.since_nudge = 0
            self.out.nudge()

    def _release(self):
        self.active = False
        self.out.button(False)

    def finish(self):
        if not self.active:
            return
        self.out.nudge()
        self._release()
        text = self.clip.read()
        if text:
            self.clip.copy(text)
            self.emit({"ev": "copied", "lines": len(text.splitlines())})
        else:
            self.emit({"ev": "empty"})

    def cancel(self):
        if self.active:
            self._release()

    def expire(self, now):
        if self.active and now - self.last_input >= SELECT_TIMEOUT:
            self._release()
            self.emit({"ev": "released"})


def parse(line):
    """Returns (command, argument), or None for anything not understood."""
    try:
        message = json.loads(line)
    except ValueError:
        return None
    if not isinstance(message, dict):
        return None
    cmd = message.get("cmd")
    if cmd in PLAIN_COMMANDS:
        return cmd, None
    if cmd == "key" and message.get("name") in COMBOS:
        return cmd, message["name"]
    n = message.get("n")
    if cmd in NUMBER_COMMANDS and type(n) is int:
        return cmd, max(-MAX_STEP, min(MAX_STEP, n))
    return None


def read_file(path):
    try:
        with open(path) as handle:
            return handle.read()
    except OSError:
        return ""


def find_dial():
    """The Dial's numbers change each time it wakes, so always look by name."""
    event = hidraw = None
    for path in glob.glob("/sys/class/input/event*"):
        if read_file(path + "/device/name").strip() == "Surface Dial System Multi Axis":
            event = "/dev/input/" + os.path.basename(path)
    for path in glob.glob("/sys/class/hidraw/hidraw*"):
        if "HID_NAME=Surface Dial" in read_file(path + "/device/uevent").splitlines():
            hidraw = "/dev/" + os.path.basename(path)
    return event, hidraw


def open_uinput():
    fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC)
    for kind in (KEY, REL):
        fcntl.ioctl(fd, UI_SET_EVBIT, kind)
    for code in (LEFT, CTRL, SHIFT, Z, ZERO):
        fcntl.ioctl(fd, UI_SET_KEYBIT, code)
    for code in (REL_X, REL_Y, WHEEL, WHEEL_HI):
        fcntl.ioctl(fd, UI_SET_RELBIT, code)
    fcntl.ioctl(fd, UI_DEV_SETUP, struct.pack("HHHH80sI", 6, 0, 0, 1, b"Omarchy Dial", 0))
    fcntl.ioctl(fd, UI_DEV_CREATE)

    def write(*events):
        data = b"".join(EVENT.pack(0, 0, *event) for event in events)
        os.write(fd, data + EVENT.pack(0, 0, SYN, 0, 0))
        time.sleep(0.004)  # keep a nudge there and back from being merged

    return fd, write


class Dial:
    def __init__(self):
        self.fd = self.hid = None
        self.original = None
        self.steps = NOTCHES_PER_TURN
        self.ticks = True

    def open(self):
        """True when opened, False when absent. Raises PermissionError."""
        event, hidraw = find_dial()
        if not event:
            return False
        try:
            self.fd = os.open(event, os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC)
            fcntl.ioctl(self.fd, EVIOCGRAB, 1)
        except PermissionError:
            self.close()
            raise
        except OSError:
            self.close()
            return False
        try:  # haptics are optional
            self.hid = os.open(hidraw, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC) if hidraw else None
            if self.hid is not None:
                report = bytearray(8)
                report[0] = 1
                fcntl.ioctl(self.hid, hid_feature(7, 8), report)
                self.original = self.original or bytes(report)
        except OSError:
            pass
        self.apply_steps()
        return True

    def apply_steps(self):
        if self.hid is None:
            return
        try:
            fcntl.ioctl(self.hid, hid_feature(6, 8), bytearray(settings_report(self.steps, self.ticks)))
        except OSError:
            pass

    def buzz(self):
        if self.hid is None:
            return
        try:
            os.write(self.hid, bytes([1, 0, 3, 0, 0]))
        except OSError:
            pass

    def restore(self):
        if self.hid is not None and self.original:
            try:
                fcntl.ioctl(self.hid, hid_feature(6, 8), bytearray(self.original))
            except OSError:
                pass

    def close(self):
        for fd in (self.fd, self.hid):
            if fd is not None:
                os.close(fd)
        self.fd = self.hid = None


def main():
    def emit(message):
        sys.stdout.write(json.dumps(message) + "\n")
        sys.stdout.flush()

    def stop(*_):
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        ui, write = open_uinput()
    except OSError:
        emit({"ev": "denied", "what": "uinput"})
        return 3

    out = Output(write)
    selection = Selection(out, Clipboard(), emit)
    dial = Dial()

    def gesture(message):
        emit(message)
        if message["ev"] == "double":
            dial.buzz()

    gestures = Gestures(gesture)
    denied = False
    pending = b""

    def unit():
        return max(1, NOTCH * NOTCHES_PER_TURN // dial.steps)

    def run(cmd, arg):
        now = time.monotonic()
        if cmd == "steps":
            dial.steps = max(1, arg)
            dial.apply_steps()
        elif cmd == "ticks":  # applied with the steps that follow
            dial.ticks = arg == 1
        elif cmd == "instant":
            gestures.instant = arg == 1
        elif cmd == "select-start":
            selection.start(now)
        elif cmd == "select-scroll":
            selection.scroll(arg * unit(), now)
        elif cmd == "select-finish":
            selection.finish()
        elif cmd == "select-cancel":
            selection.cancel()
        elif cmd == "scroll":
            out.scroll(arg * unit())
        elif cmd == "zoom":
            out.zoom(arg)
        elif cmd == "key":
            out.key(arg)

    try:
        while True:
            if dial.fd is None:
                try:
                    if dial.open():
                        denied = False
                        emit({"ev": "ready"})
                except PermissionError:
                    # udev may still be applying the rule just after it wakes.
                    time.sleep(0.5)
                    try:
                        if dial.open():
                            emit({"ev": "ready"})
                    except PermissionError:
                        if not denied:
                            denied = True
                            emit({"ev": "denied", "what": "dial"})

            sources = [0] + ([dial.fd] if dial.fd is not None else [])
            ready = select.select(sources, [], [], 0.02 if gestures.waiting else 0.5)[0]
            now = time.monotonic()

            if 0 in ready:
                chunk = os.read(0, 65536)
                if not chunk:
                    return 0
                *lines, pending = (pending + chunk).split(b"\n")
                for line in lines:
                    command = parse(line)
                    if command:
                        try:
                            run(*command)
                        except (OSError, subprocess.SubprocessError) as error:
                            print(f"dial: {command[0]} failed: {type(error).__name__}", file=sys.stderr)
                            selection.active = False
                            out.release_all()
                            emit({"ev": "released"})

            if dial.fd is not None and dial.fd in ready:
                try:
                    data = os.read(dial.fd, EVENT.size * 64)
                    turned = 0
                    for _, _, kind, code, value in EVENT.iter_unpack(data):
                        if kind == REL and code == REL_DIAL:
                            turned += value
                        elif kind == KEY and code == BTN_0:
                            if turned:
                                gestures.turn(turned)
                                turned = 0
                            if value == 1:
                                gestures.press(now)
                            elif value == 0:
                                gestures.release(now)
                    if turned:
                        gestures.turn(turned)
                except BlockingIOError:
                    pass
                except OSError:  # asleep or out of range
                    dial.close()
                    gestures.reset()
                    selection.cancel()
                    emit({"ev": "gone"})

            gestures.tick(now)
            selection.expire(now)
    except BrokenPipeError:
        return 0
    finally:
        out.release_all()
        dial.restore()
        dial.close()
        fcntl.ioctl(ui, UI_DEV_DESTROY)
        os.close(ui)


if __name__ == "__main__":
    sys.exit(main())
