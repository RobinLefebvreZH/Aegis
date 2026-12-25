# AEGIS portable: transaction approval demo for the Raspberry Pi Pico 2 (MicroPython)
#
# RESEARCH PROTOTYPE. Made-up transfers and a throwaway test key only.
# The key lies unprotected in the Pico's memory, and the signing code is not
# hardened against timing or power attacks. Never use it with real value.
#
# It shows sample transfers, checks them against the rules, asks for a physical
# decision, and writes a signed, chained receipt for every outcome.
# Same wiring as aegis_test.py.

from machine import Pin, SPI
from time import sleep_ms, ticks_ms, ticks_diff
import framebuf
import hashlib
import json
import os
from binascii import hexlify, unhexlify

FLIP = False            # Picture upside down? Change to True.
HOLD_MS = 1500          # How long approve must be held
EXPIRY_MS = 60_000      # How long a request stays valid
LOG_FILE = "aegis_receipts.jsonl"
KEY_FILE = "aegis_test_key.json"

# ---------------------------------------------------------------- rules

POLICY = {
    "asset": "DEMO-BOND-1",
    "max_amount": 1000,
    "countries": ("BE", "CH"),
    "holders": {"Holder A": "CH", "Holder B": "BE", "Holder C": "US"},
}


def policy_text():
    holders = POLICY["holders"]
    return "\n".join((
        "asset=" + POLICY["asset"],
        "max_amount=%d" % POLICY["max_amount"],
        "countries=" + ",".join(sorted(POLICY["countries"])),
        "holders=" + ",".join(n + ":" + holders[n] for n in sorted(holders)),
    ))


def check(req, used):
    """The reason a transfer must be blocked, or None if every rule passes."""
    holders = POLICY["holders"]
    if req["request"] in used:
        return "Request already used"
    if req["asset"] != POLICY["asset"]:
        return "Unknown asset"
    if type(req["amount"]) is not int or req["amount"] <= 0:
        return "Invalid amount"
    if req["amount"] > POLICY["max_amount"]:
        return "Amount over limit"
    if req["sender"] not in holders:
        return "Sender not eligible"
    if req["receiver"] not in holders:
        return "Receiver not eligible"
    for who in (req["sender"], req["receiver"]):
        if holders[who] not in POLICY["countries"]:
            return "Country not allowed"
    return None


def samples(batch):
    def make(n, sender, receiver, amount):
        return {"request": "D%d-%d" % (batch, n), "asset": "DEMO-BOND-1",
                "sender": sender, "receiver": receiver, "amount": amount}
    return [
        make(1, "Holder A", "Holder B", 250),
        make(2, "Holder A", "Holder X", 100),
        make(3, "Holder B", "Holder A", 5000),
        make(4, "Holder A", "Holder C", 50),
        make(1, "Holder A", "Holder B", 250),   # the first one, sent again
        make(5, "Holder B", "Holder A", 75),
    ]


# ---------------------------------------------------------------- signing
# ECDSA on secp256k1 (the curve Ethereum uses) over SHA-256, nonce by RFC 6979.

P = 2**256 - 2**32 - 977
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
     0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)


def sha256(data):
    return hashlib.sha256(data).digest()


def hexs(data):
    return hexlify(data).decode()


def to_int(b):
    return int(hexs(b), 16)


def to_bytes(n):
    return unhexlify("%064x" % n)


def hmac(key, msg):
    key = key + bytes(64 - len(key))
    return sha256(bytes(b ^ 0x5C for b in key) + sha256(bytes(b ^ 0x36 for b in key) + msg))


def inverse(a, m):
    r0, r1, s0, s1 = m, a % m, 0, 1
    while r1:
        q = r0 // r1
        r0, r1 = r1, r0 - q * r1
        s0, s1 = s1, s0 - q * s1
    return s0 % m


def double(p):
    x, y, z = p
    if not z:
        return p
    a = y * y % P
    b = 4 * x * a % P
    c = 3 * x * x % P
    x3 = (c * c - 2 * b) % P
    return x3, (c * (b - x3) - 8 * a * a) % P, 2 * y * z % P


def add(p, q):
    if not p[2]:
        return q
    if not q[2]:
        return p
    z1, z2 = p[2] * p[2] % P, q[2] * q[2] % P
    u1, u2 = p[0] * z2 % P, q[0] * z1 % P
    s1, s2 = p[1] * z2 * q[2] % P, q[1] * z1 * p[2] % P
    if u1 == u2:
        return double(p) if s1 == s2 else (0, 1, 0)
    h, r = (u2 - u1) % P, (s2 - s1) % P
    hh = h * h % P
    hhh, v = h * hh % P, u1 * hh % P
    x3 = (r * r - hhh - 2 * v) % P
    return x3, (r * (v - x3) - s1 * hhh) % P, h * p[2] * q[2] % P


def multiply(k):
    p = (G[0], G[1], 1)
    out = (0, 1, 0)
    for bit in "{:0256b}".format(k):
        out = double(out)
        if bit == "1":
            out = add(out, p)
    zi = inverse(out[2], P)
    zz = zi * zi % P
    return out[0] * zz % P, out[1] * zz * zi % P


def sign(secret, message):
    h = sha256(message)
    e = to_int(h)
    seed = to_bytes(secret) + to_bytes(e % N)
    v, k = b"\x01" * 32, b"\x00" * 32
    for step in (b"\x00", b"\x01"):
        k = hmac(k, v + step + seed)
        v = hmac(k, v)
    while True:
        v = hmac(k, v)
        nonce = to_int(v)
        if 0 < nonce < N:
            r = multiply(nonce)[0] % N
            s = inverse(nonce, N) * (e + r * secret) % N
            if r and s:
                return hexs(to_bytes(r) + to_bytes(min(s, N - s)))
        k = hmac(k, v + b"\x00")
        v = hmac(k, v)


def public_key(secret):
    x, y = multiply(secret)
    return ("03" if y & 1 else "02") + "%064x" % x


def exists(name):
    try:
        os.stat(name)
        return True
    except OSError:
        return False


def load_key():
    if exists(KEY_FILE):
        with open(KEY_FILE) as f:
            data = json.loads(f.read())
        return int(data["test_secret"], 16), data["public"]
    if exists(LOG_FILE):
        raise ValueError("Receipts without key")
    secret = 0
    while not 0 < secret < N:
        secret = to_int(os.urandom(32))
    public = public_key(secret)
    with open(KEY_FILE, "w") as f:
        f.write(json.dumps({"test_secret": "%064x" % secret, "public": public}))
    return secret, public


# ---------------------------------------------------------------- receipts

FIELDS = ("version", "seq", "request", "asset", "sender", "receiver", "amount",
          "decision", "reason", "policy", "prev", "key")


def receipt_text(rec):
    return "\n".join(k + "=" + str(rec[k]) for k in FIELDS)


def receipt_hash(rec):
    return hexs(sha256((receipt_text(rec) + "\nsig=" + rec["sig"]).encode()))


class Log:
    def __init__(self):
        self.secret, self.public = load_key()
        self.policy = hexs(sha256(policy_text().encode()))
        self.seq, self.prev, self.used, self.batch = 0, "0" * 64, set(), 1
        if exists(LOG_FILE):
            with open(LOG_FILE) as f:
                for row in f:
                    rec = json.loads(row)
                    if rec["seq"] != self.seq + 1 or rec["prev"] != self.prev:
                        raise ValueError("Receipt chain broken")
                    self.seq, self.prev = rec["seq"], receipt_hash(rec)
                    self.used.add(rec["request"])
                    self.batch = int(rec["request"][1:].split("-")[0]) + 1

    def write(self, req, decision, reason):
        rec = {"version": "AEGIS-DEMO-1", "seq": self.seq + 1, "decision": decision,
               "reason": reason, "policy": self.policy, "prev": self.prev,
               "key": self.public}
        for k in ("request", "asset", "sender", "receiver", "amount"):
            rec[k] = req[k]
        rec["sig"] = sign(self.secret, receipt_text(rec).encode())
        row = json.dumps(rec)
        with open(LOG_FILE, "a") as f:
            f.write(row + "\n")
        self.seq, self.prev = rec["seq"], receipt_hash(rec)
        self.used.add(req["request"])
        print(row)
        return rec


# ---------------------------------------------------------------- screen and keys

W, H = 240, 320


def color(r, g, b):
    c = (r & 0xF8) << 8 | (g & 0xFC) << 3 | b >> 3
    return (c & 0xFF) << 8 | c >> 8


INK = color(12, 14, 18)
PANEL = color(34, 38, 46)
WHITE = color(255, 255, 255)
DIM = color(150, 158, 170)
GREEN = color(30, 170, 90)
RED = color(215, 50, 50)
AMBER = color(255, 180, 40)

led = Pin(9, Pin.OUT, value=0)
lcd_cs = Pin(17, Pin.OUT, value=1)
lcd_dc = Pin(20, Pin.OUT, value=0)
lcd_rst = Pin(15, Pin.OUT, value=1)
lcd = SPI(0, baudrate=10_000_000, sck=Pin(18), mosi=Pin(19), miso=Pin(16))
approve = Pin(14, Pin.IN, Pin.PULL_UP)
reject = Pin(13, Pin.IN, Pin.PULL_UP)

buf = bytearray(W * H * 2)
fb = framebuf.FrameBuffer(buf, W, H, framebuf.RGB565)
glyph_buf = bytearray(8)
glyph = framebuf.FrameBuffer(glyph_buf, 8, 8, framebuf.MONO_HLSB)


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
    for c, d in ((0xC0, b"\x23"), (0xC1, b"\x10"), (0xC5, b"\x3e\x28"), (0xC7, b"\x86"),
                 (0x36, b"\x88" if FLIP else b"\x48"), (0x3A, b"\x55"),
                 (0xB1, b"\x00\x18"), (0xB6, b"\x08\x82\x27")):
        command(c, d)
    command(0x11)
    sleep_ms(120)
    command(0x29)


def show(top=0, bottom=H):
    command(0x2A, bytes([0, 0, 0, W - 1]))
    command(0x2B, bytes([top >> 8, top & 0xFF, (bottom - 1) >> 8, (bottom - 1) & 0xFF]))
    command(0x2C, memoryview(buf)[top * W * 2:bottom * W * 2])


def text(s, x, y, c, size=1):
    if size == 1:
        fb.text(s, x, y, c)
        return
    for ch in s:
        glyph.fill(0)
        glyph.text(ch, 0, 0, 1)
        for j in range(8):
            for i in range(8):
                if glyph_buf[j] & (0x80 >> i):
                    fb.fill_rect(x + i * size, y + j * size, size, size, c)
        x += 8 * size


def center(s, y, c, size=1, x0=0, x1=W):
    text(s, x0 + (x1 - x0 - 8 * size * len(s)) // 2, y, c, size)


def header(title, c):
    fb.fill(INK)
    fb.fill_rect(0, 0, W, 36, c)
    center(title, 10, WHITE, 2)


def details(req):
    center("%d units" % req["amount"], 50, WHITE, 3 if req["amount"] < 1000 else 2)
    y = 88
    for name, value in (("Asset", req["asset"]), ("From", req["sender"]),
                        ("To", req["receiver"]), ("Request", req["request"])):
        fb.fill_rect(10, y, 220, 26, PANEL)
        text(name, 18, y + 9, DIM)
        text(value, 222 - 8 * len(value), y + 9, WHITE)
        y += 30


def footer(s="Sample data, test key"):
    center(s, 306, DIM)


def wait_release():
    while not approve() or not reject():
        sleep_ms(10)
    sleep_ms(40)


def wait_key():
    wait_release()
    while approve() and reject():
        sleep_ms(10)
    wait_release()


def home(log):
    header("AEGIS", PANEL)
    center("Ready", 80, WHITE, 3)
    center("Receipts: %d" % log.seq, 126, WHITE)
    center("Test key", 160, DIM)
    k = log.public
    center(k[:16], 178, WHITE)
    center(k[-16:], 194, WHITE)
    center("Press a key for the", 236, AMBER)
    center("next sample transfer", 252, AMBER)
    footer("Research prototype")
    show()


def review(req):
    """Physical decision: APPROVED, REJECTED or EXPIRED."""
    header("REVIEW", PANEL)
    details(req)
    center("Rules passed", 214, GREEN)
    fb.fill_rect(8, 250, 108, 46, RED)
    fb.fill_rect(124, 250, 108, 46, GREEN)
    center("REJECT", 262, WHITE, 1, 8, 116)
    center("press", 276, WHITE, 1, 8, 116)
    center("APPROVE", 262, WHITE, 1, 124, 232)
    center("hold", 276, WHITE, 1, 124, 232)
    footer()
    show()
    start, held, drawn = ticks_ms(), None, None
    fresh = False                  # a key held from before must not count
    while True:
        now = ticks_ms()
        left = EXPIRY_MS - ticks_diff(now, start)
        if left <= 0:
            return "EXPIRED"
        if not fresh:
            fresh = bool(approve() and reject())
        elif not reject():
            return "REJECTED"      # reject always wins
        elif approve():
            held = None
        elif held is None:
            held = now
        part = 0 if held is None else min(224, 224 * ticks_diff(now, held) // HOLD_MS)
        if held is not None and ticks_diff(now, held) >= HOLD_MS:
            return "APPROVED"
        state = (left // 1000, part // 8)
        if state != drawn:
            fb.fill_rect(0, 228, W, 20, INK)
            if held is None:
                center("Expires in %d s" % (left // 1000 + 1), 232, AMBER)
            else:
                fb.fill_rect(8, 230, 224, 12, PANEL)
                fb.fill_rect(8, 230, part, 12, GREEN)
            show(228, 248)
            drawn = state
        sleep_ms(10)


def result(req, rec, c):
    header(rec["decision"], c)
    details(req)
    center(rec["reason"], 218, WHITE)
    center("Signed receipt no. %d" % rec["seq"], 240, WHITE)
    center("Press a key", 272, AMBER)
    footer()
    show()


def main():
    start_screen()
    led(1)
    header("AEGIS", PANEL)
    center("Starting...", 150, WHITE, 2)
    show()
    try:
        log = Log()
    except (ValueError, KeyError, OSError) as e:
        header("STOPPED", RED)
        center("Key or receipts damaged", 130, WHITE)
        center(str(e)[:28], 154, WHITE)
        footer("Nothing will be signed")
        show()
        raise
    print("AEGIS demo. Test key:", log.public)
    while True:
        for req in samples(log.batch):
            home(log)
            wait_key()
            reason = check(req, log.used)
            if reason:
                decision, c = "BLOCKED", RED
            else:
                decision = review(req)
                c = {"APPROVED": GREEN, "REJECTED": RED, "EXPIRED": PANEL}[decision]
                reason = {"APPROVED": "Approved by hand", "REJECTED": "Rejected by hand",
                          "EXPIRED": "No decision in time"}[decision]
            header("SIGNING", PANEL)
            center("Writing receipt", 150, WHITE)
            show()
            rec = log.write(req, decision, reason)
            result(req, rec, c)
            wait_key()
        log.batch += 1


if __name__ == "__main__":
    main()
