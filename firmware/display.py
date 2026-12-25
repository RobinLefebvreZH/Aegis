# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Robin Lefebvre. See NOTICE and TERMS.md.
#
# Screen (ILI9341), backlight and the two keys. Pins: docs/DEVICE_WIRING.md.

from machine import Pin, SPI
from time import sleep_ms
import framebuf

FLIP = False            # Picture upside down? Change to True.
W, H = 240, 320


def color(r, g, b):
    # The screen wants the two bytes the other way round.
    c = (r & 0xF8) << 8 | (g & 0xFC) << 3 | b >> 3
    return (c & 0xFF) << 8 | c >> 8


INK = color(12, 14, 18)
PANEL = color(34, 38, 46)
WHITE = color(255, 255, 255)
DIM = color(150, 158, 170)
GREEN = color(30, 170, 90)
RED = color(215, 50, 50)
AMBER = color(255, 180, 40)

approve = Pin(14, Pin.IN, Pin.PULL_UP)
reject = Pin(13, Pin.IN, Pin.PULL_UP)

_led = Pin(9, Pin.OUT, value=0)
_cs = Pin(17, Pin.OUT, value=1)
_dc = Pin(20, Pin.OUT, value=0)
_rst = Pin(15, Pin.OUT, value=1)
_lcd = SPI(0, baudrate=10_000_000, sck=Pin(18), mosi=Pin(19), miso=Pin(16))
_buf = bytearray(W * H * 2)
_view = memoryview(_buf)
_fb = framebuf.FrameBuffer(_buf, W, H, framebuf.RGB565)
_glyph_buf = bytearray(8)
_glyph = framebuf.FrameBuffer(_glyph_buf, 8, 8, framebuf.MONO_HLSB)


def _command(c, data=b""):
    _cs(0)
    _dc(0)
    _lcd.write(bytes([c]))
    if data:
        _dc(1)
        _lcd.write(data)
    _cs(1)


def start():
    _rst(0)
    sleep_ms(20)
    _rst(1)
    sleep_ms(150)
    _command(0x01)
    sleep_ms(150)
    for c, d in ((0xC0, b"\x23"), (0xC1, b"\x10"), (0xC5, b"\x3e\x28"), (0xC7, b"\x86"),
                 (0x36, b"\x88" if FLIP else b"\x48"), (0x3A, b"\x55"),
                 (0xB1, b"\x00\x18"), (0xB6, b"\x08\x82\x27")):
        _command(c, d)
    _command(0x11)
    sleep_ms(120)
    _command(0x29)
    _led(1)


def show(top=0, bottom=H):
    _command(0x2A, bytes([0, 0, 0, W - 1]))
    _command(0x2B, bytes([top >> 8, top & 0xFF, (bottom - 1) >> 8, (bottom - 1) & 0xFF]))
    _command(0x2C, _view[top * W * 2:bottom * W * 2])


def rect(x, y, w, h, c):
    _fb.fill_rect(x, y, w, h, c)


def text(s, x, y, c, size=1):
    if size == 1:
        _fb.text(s, x, y, c)
        return
    for ch in s:
        _glyph.fill(0)
        _glyph.text(ch, 0, 0, 1)
        for j in range(8):
            for i in range(8):
                if _glyph_buf[j] & (0x80 >> i):
                    _fb.fill_rect(x + i * size, y + j * size, size, size, c)
        x += 8 * size


def center(s, y, c, size=1, x0=0, x1=W):
    text(s, x0 + (x1 - x0 - 8 * size * len(s)) // 2, y, c, size)


def header(title, c):
    _fb.fill(INK)
    rect(0, 0, W, 36, c)
    center(title, 10, WHITE, 2)


def row(y, name, value, c=WHITE):
    rect(10, y, 220, 22, PANEL)
    text(name, 16, y + 7, DIM)
    text(value, 224 - 8 * len(value), y + 7, c)
