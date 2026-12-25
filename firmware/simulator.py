# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Robin Lefebvre. See NOTICE and TERMS.md.
"""Runs the real firmware on a computer, with a simulated screen and keys (macOS and Linux).

    python3 firmware/simulator.py

It prints the path of a virtual serial port for the interface, then every screen as text. Type
"a" and Enter to hold approve, "r" and Enter to press reject. State is kept in .simulator/, with
its own test key. It shows how AEGIS works; it gives none of the protection of a separate device.
"""
import os
import pty
import select
import shutil
import sys
import time
import tty
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATE = Path(os.environ.get("AEGIS_SIM_STATE", HERE.parent / ".simulator"))
APPROVE, REJECT = 14, 13
_screen, _last = {}, [""]
_held = {APPROVE: 0.0, REJECT: 0.0}
_keys_open = [True]


class Pin:
    OUT = IN = PULL_UP = 0

    def __init__(self, n, *args, value=None):
        self.n = n

    def __call__(self, value=None):
        return 0 if time.monotonic() < _held.get(self.n, 0) else 1


class SPI:
    def __init__(self, *args, **kw):
        pass

    def write(self, data):
        pass


class FrameBuffer:
    """Keeps the texts of the screen instead of its pixels."""

    def __init__(self, *args):
        pass

    def fill(self, c):
        _screen.clear()

    def fill_rect(self, x, y, w, h, c):
        for k in [k for k in _screen if y <= k[0] < y + h and x <= k[1] < x + w]:
            del _screen[k]

    def text(self, s, x, y, c):
        _screen[(y, x)] = s


def install():
    sys.modules["machine"] = types.SimpleNamespace(Pin=Pin, SPI=SPI)
    sys.modules["framebuf"] = types.SimpleNamespace(FrameBuffer=FrameBuffer, RGB565=0, MONO_HLSB=0)
    time.sleep_ms = sleep_ms
    time.ticks_ms = lambda: int(time.monotonic() * 1000)
    time.ticks_diff = lambda a, b: a - b
    sys.path.insert(0, str(HERE))
    import display
    display.text = lambda s, x, y, c, size=1: _screen.__setitem__((y, x), s)
    return display


def screen_text():
    rows = {}
    for (y, x), s in sorted(_screen.items()):
        rows.setdefault(y, []).append(s)
    return "\n".join("  | " + "   ".join(r) for r in rows.values())


def print_screen():
    now = "\n".join(r for r in screen_text().split("\n") if "Closes in" not in r)
    if now != _last[0]:
        _last[0] = now
        print("  +" + "-" * 40 + "\n" + now + "\n", flush=True)


def sleep_ms(ms):
    print_screen()
    if _keys_open[0] and select.select([sys.stdin], [], [], 0)[0]:
        typed = sys.stdin.readline()
        if not typed:
            _keys_open[0] = False
        typed = typed.strip().lower()
        if typed == "a":
            _held[APPROVE] = time.monotonic() + 1.8
        elif typed == "r":
            _held[REJECT] = time.monotonic() + 0.2
    time.sleep(ms / 1000)


def main():
    install()
    STATE.mkdir(parents=True, exist_ok=True)
    if not (STATE / "aegis_rules.json").exists():
        shutil.copy(HERE / "aegis_rules.json", STATE)
    os.chdir(STATE)
    device, computer = pty.openpty()
    tty.setraw(computer)
    import main as firmware

    def send(msg):
        os.write(device, (firmware.json.dumps(msg) + "\n").encode())

    def lines():
        data = b""
        while True:
            while select.select([device], [], [], 0)[0]:
                data += os.read(device, 4096)
            while b"\n" in data:
                line, data = data.split(b"\n", 1)
                yield line.decode("utf-8", "replace").strip()
            yield None
            sleep_ms(10)

    firmware.send = send
    print(f"Simulated AEGIS on {os.ttyname(computer)}")
    print('Type "a" and Enter to hold approve, "r" and Enter to press reject.\n', flush=True)
    firmware.main(lines)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
