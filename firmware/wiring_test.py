# AEGIS portable: wiring test for the Raspberry Pi Pico 2 (MicroPython)
# Research prototype. It signs nothing and holds no keys.
#
# Screen  VCC 3V3 | LED GP9 | GND | CS GP17 | RESET GP15 | DC GP20 | SDI GP19 | SCK GP18
# Touch   T_CLK GP10 | T_DIN GP11 | T_DO GP12 | T_CS GP21 | T_IRQ GP22
# Buttons approve GP14 to GND | reject GP13 to GND

from machine import Pin, SPI
from time import sleep_ms, ticks_ms, ticks_diff
import framebuf

FLIP = False   # Picture upside down? Change to True.

W, H = 240, 320


def color(r, g, b):
    # The screen wants the two bytes the other way round.
    c = (r & 0xF8) << 8 | (g & 0xFC) << 3 | b >> 3
    return (c & 0xFF) << 8 | c >> 8


BLACK = color(0, 0, 0)
WHITE = color(255, 255, 255)
RED = color(230, 40, 40)
GREEN = color(30, 190, 90)
BLUE = color(40, 90, 230)
GREY = color(90, 96, 104)
AMBER = color(255, 180, 40)

led = Pin(9, Pin.OUT, value=0)
lcd_cs = Pin(17, Pin.OUT, value=1)
lcd_dc = Pin(20, Pin.OUT, value=0)
lcd_rst = Pin(15, Pin.OUT, value=1)
lcd = SPI(0, baudrate=10_000_000, sck=Pin(18), mosi=Pin(19), miso=Pin(16))

t_cs = Pin(21, Pin.OUT, value=1)
t_irq = Pin(22, Pin.IN, Pin.PULL_UP)
tp = SPI(1, baudrate=1_000_000, sck=Pin(10), mosi=Pin(11), miso=Pin(12))

approve = Pin(14, Pin.IN, Pin.PULL_UP)
reject = Pin(13, Pin.IN, Pin.PULL_UP)

buf = bytearray(W * H * 2)
fb = framebuf.FrameBuffer(buf, W, H, framebuf.RGB565)


def command(c, data=b""):
    lcd_cs(0)
    lcd_dc(0)
    lcd.write(bytes([c]))
    if data:
        lcd_dc(1)
        lcd.write(data)
    lcd_cs(1)


def start_screen():
    lcd_rst(0)
    sleep_ms(20)
    lcd_rst(1)
    sleep_ms(150)
    command(0x01)
    sleep_ms(150)
    command(0xC0, b"\x23")
    command(0xC1, b"\x10")
    command(0xC5, b"\x3e\x28")
    command(0xC7, b"\x86")
    command(0x36, b"\x88" if FLIP else b"\x48")
    command(0x3A, b"\x55")
    command(0xB1, b"\x00\x18")
    command(0xB6, b"\x08\x82\x27")
    command(0x11)
    sleep_ms(120)
    command(0x29)


def show():
    command(0x2A, bytes([0, 0, (W - 1) >> 8, (W - 1) & 0xFF]))
    command(0x2B, bytes([0, 0, (H - 1) >> 8, (H - 1) & 0xFF]))
    command(0x2C, buf)


def raw(cmd):
    out = bytearray(3)
    tp.write_readinto(bytes([cmd, 0, 0]), out)
    return (out[1] << 8 | out[2]) >> 3


def touch():
    # None when nothing touches the screen.
    if t_irq():
        return None
    t_cs(0)
    xs = sorted([raw(0xD0) for _ in range(5)])
    ys = sorted([raw(0x90) for _ in range(5)])
    t_cs(1)
    x, y = xs[2], ys[2]
    if t_irq() or not (100 < x < 4000 and 100 < y < 4000):
        return None
    return x, y


def line(y, name, ok, waiting):
    fb.fill_rect(12, y, 216, 34, GREEN if ok else GREY)
    fb.text(name, 22, y + 13, WHITE)
    word = "OK" if ok else waiting
    fb.text(word, 218 - 8 * len(word), y + 13, WHITE)


def page(done, dot, held):
    fb.fill(BLACK)
    fb.text("AEGIS WIRING TEST", 52, 14, WHITE)
    fb.text("research prototype", 48, 30, AMBER)
    line(52, "Screen", True, "")
    line(92, "Touch", done["touch"], "tap here")
    line(132, "Approve", done["approve"], "press it")
    line(172, "Reject", done["reject"], "press it")
    if held:
        fb.text("Held: " + held, 12, 222, WHITE)
    if dot:
        fb.text("Touch x%d y%d" % dot, 12, 240, WHITE)
    if all(done.values()):
        fb.fill_rect(0, 266, W, 54, GREEN)
        fb.text("ALL WORKING", 76, 289, WHITE)
    show()


def main():
    print("AEGIS wiring test")
    start_screen()
    led(1)
    print("Backlight on. You should see red, green, then blue.")
    for name, c in (("red", RED), ("green", GREEN), ("blue", BLUE)):
        fb.fill(c)
        fb.text(name, 100, 156, WHITE)
        show()
        sleep_ms(900)

    for name, pin in (("Approve", approve), ("Reject", reject)):
        if not pin():
            print(name, "reads as pressed already: use two legs diagonally across.")

    # Only a release followed by a press counts, so a short cannot pass.
    done = {"touch": False, "approve": False, "reject": False}
    was = {"approve": approve(), "reject": reject()}
    last, drawn = None, ticks_ms()
    page(done, None, "")
    while True:
        held = ""
        for name, pin in (("approve", approve), ("reject", reject)):
            up = pin()
            if not up:
                held = name
                if was[name]:
                    print(name, "pressed")
                    done[name] = True
            was[name] = up
        p = touch()
        if p:
            if not done["touch"]:
                print("touch works", p)
            done["touch"] = True
        state = (dict(done), p, held)
        if state != last and ticks_diff(ticks_ms(), drawn) > 150:
            page(done, p, held)
            last, drawn = state, ticks_ms()
        sleep_ms(10)


main()
