# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Robin Lefebvre. See NOTICE and TERMS.md.
#
# AEGIS: physical approval of transfers of ledger-based securities (Raspberry Pi Pico 2, MicroPython).
#
# RESEARCH PROTOTYPE. Not audited. Synthetic data, test networks and a throwaway test key only: the
# key lies unprotected in the Pico's memory and anyone with USB access can read it.
#
# A computer sends a request over USB as one line of JSON. AEGIS trusts nothing in it: it checks the
# request against its own rules, shows what it is about to sign on its own screen, and signs only
# after the approve key was held. Every outcome, also a refusal, is written as a signed receipt
# chained to the previous one. Messages: docs/ARCHITECTURE.md.

import json
import os
import sys
import time
from time import sleep_ms, ticks_diff, ticks_ms

import crypto
import display as d

HOLD_MS = 1500          # How long approve must be held
REVIEW_MS = 60_000      # How long a request waits for a decision
MAX_LINE = 1024
KEY_FILE = "aegis_test_key.json"
PAIR_FILE = "aegis_pair.json"
RULES_FILE = "aegis_rules.json"
LOG_FILE = "aegis_receipts_v2.jsonl"
NETWORKS = {11155111: "Sepolia", 31337: "Local test"}
FIELDS = ("version", "seq", "id", "asset", "from", "to", "amount", "nonce", "deadline", "chain",
          "contract", "decision", "reason", "rules", "approval", "prev", "key")


# ---------------------------------------------------------------- files

def exists(name):
    try:
        os.stat(name)
        return True
    except OSError:
        return False


def read_json(name):
    with open(name) as f:
        return json.loads(f.read())


def write_json(name, data):
    with open(name, "w") as f:
        f.write(json.dumps(data))


# ---------------------------------------------------------------- key

class Key:
    def __init__(self):
        if exists(KEY_FILE):
            self.secret = int(read_json(KEY_FILE)["test_secret"], 16)
            if not 0 < self.secret < crypto.N:
                raise ValueError("Key file damaged")
        elif exists(LOG_FILE):
            raise ValueError("Receipts without key")
        else:
            self.secret = 0
            while not 0 < self.secret < crypto.N:
                self.secret = crypto.to_int(os.urandom(32))
            write_json(KEY_FILE, {"test_secret": "%064x" % self.secret})
        x, y = crypto.multiply(self.secret)
        self.public = ("03" if y & 1 else "02") + "%064x" % x
        self.address = crypto.address(x, y)

    def sign(self, digest):
        v, r, s = crypto.sign(self.secret, digest)
        return crypto.hexs(r) + crypto.hexs(s) + "%02x" % v


# ---------------------------------------------------------------- rules

class Rules:
    def __init__(self, data):
        self.asset = data["asset"]
        self.max_amount = data["max_amount"]
        self.countries = sorted(data["countries"])
        self.holders = {k.lower(): v for k, v in data["holders"].items()}
        text = "\n".join([
            "asset=" + self.asset,
            "max_amount=%d" % self.max_amount,
            "countries=" + ",".join(self.countries),
        ] + ["holder=%s,%s,%s" % (a, self.holders[a]["name"], self.holders[a]["country"])
             for a in sorted(self.holders)])
        self.hash = crypto.sha256(text.encode())

    def name(self, addr):
        h = self.holders.get(addr)
        return h["name"] if h else "UNKNOWN"

    def check(self, req, own_address, used):
        """The reason a transfer must be blocked, or None if every rule passes."""
        if req["id"] in used:
            return "Request already used"
        if req["to"] == own_address:
            return "Receiver is this device"
        if req["to"] not in self.holders:
            return "Receiver not eligible"
        if self.holders[req["to"]]["country"] not in self.countries:
            return "Country not allowed"
        if req["amount"] > self.max_amount:
            return "Amount over limit"
        return None


# ---------------------------------------------------------------- receipts

def receipt_text(rec):
    return "\n".join([k + "=" + str(rec[k]) for k in FIELDS])


def receipt_hash(rec):
    return crypto.hexs(crypto.sha256((receipt_text(rec) + "\nsig=" + rec["sig"]).encode()))


class Log:
    def __init__(self, key):
        self.key, self.seq, self.prev, self.used = key, 0, "0" * 64, set()
        if exists(LOG_FILE):
            with open(LOG_FILE) as f:
                for line in f:
                    rec = json.loads(line)
                    if rec["seq"] != self.seq + 1 or rec["prev"] != self.prev or rec["key"] != key.public:
                        raise ValueError("Receipt chain broken")
                    self.seq, self.prev = rec["seq"], receipt_hash(rec)
                    self.used.add(rec["id"])

    def write(self, rec):
        rec["version"], rec["seq"], rec["prev"], rec["key"] = "AEGIS-2", self.seq + 1, self.prev, self.key.public
        rec["sig"] = self.key.sign(crypto.sha256(receipt_text(rec).encode()))[:128]
        with open(LOG_FILE, "a") as f:
            f.write(json.dumps(rec) + "\n")
        self.seq, self.prev = rec["seq"], receipt_hash(rec)
        self.used.add(rec["id"])
        return rec


# ---------------------------------------------------------------- requests

def is_int(v, low, high):
    return type(v) is int and low <= v <= high


def is_address(v):
    return type(v) is str and len(v) == 42 and v[:2] == "0x" and all(
        [c in "0123456789abcdefABCDEF" for c in v[2:]])


def parse_request(msg):
    rid = msg.get("id")
    if type(rid) is not str or not 1 <= len(rid) <= 24 or not all(
            [c in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-" for c in rid]):
        raise ValueError("Invalid request number")
    if not is_address(msg.get("to")):
        raise ValueError("Invalid receiver")
    if not is_int(msg.get("amount"), 1, 999_999_999):
        raise ValueError("Invalid amount")
    if not is_int(msg.get("nonce"), 0, 2**32):
        raise ValueError("Invalid nonce")
    if not is_int(msg.get("deadline"), 1, 4_102_444_800):
        raise ValueError("Invalid deadline")
    return {"id": rid, "to": msg["to"].lower(), "amount": msg["amount"], "nonce": msg["nonce"],
            "deadline": msg["deadline"]}


def utc(seconds):
    t = time.gmtime(seconds)
    return "%04d-%02d-%02d %02d:%02d" % (t[0], t[1], t[2], t[3], t[4])


# ---------------------------------------------------------------- screens

def show_address(addr, y, c):
    full = crypto.checksum(addr)
    d.center(full[:21], y, c)
    d.center(full[21:], y + 12, c)


def wait_release():
    while not d.approve() or not d.reject():
        sleep_ms(10)
    sleep_ms(40)


def wait_key(limit_ms=8000):
    wait_release()
    start = ticks_ms()
    while d.approve() and d.reject() and ticks_diff(ticks_ms(), start) < limit_ms:
        sleep_ms(10)
    wait_release()


def decide():
    """Physical decision on what the screen shows: APPROVED, REJECTED or EXPIRED."""
    d.rect(8, 268, 108, 34, d.RED)
    d.rect(124, 268, 108, 34, d.GREEN)
    d.center("REJECT", 274, d.WHITE, 1, 8, 116)
    d.center("press", 287, d.WHITE, 1, 8, 116)
    d.center("APPROVE", 274, d.WHITE, 1, 124, 232)
    d.center("hold", 287, d.WHITE, 1, 124, 232)
    d.center("Research prototype, test key", 308, d.DIM)
    d.show()
    start, held, drawn = ticks_ms(), None, None
    fresh = False                  # a key held from before must not count
    while True:
        now = ticks_ms()
        left = REVIEW_MS - ticks_diff(now, start)
        if left <= 0:
            return "EXPIRED"
        if not fresh:
            fresh = bool(d.approve() and d.reject())
        elif not d.reject():
            return "REJECTED"      # reject always wins
        elif d.approve():
            held = None
        elif held is None:
            held = now
        part = 0 if held is None else min(224, 224 * ticks_diff(now, held) // HOLD_MS)
        if held is not None and ticks_diff(now, held) >= HOLD_MS:
            return "APPROVED"
        state = (left // 1000, part // 8)
        if state != drawn:
            d.rect(0, 246, d.W, 18, d.INK)
            if held is None:
                d.center("Closes in %d s" % (left // 1000 + 1), 250, d.AMBER)
            else:
                d.rect(8, 249, 224, 10, d.PANEL)
                d.rect(8, 249, part, 10, d.GREEN)
            d.show(246, 264)
            drawn = state
        sleep_ms(10)


def show_transfer(req, rules):
    d.center("%d shares" % req["amount"], 46, d.WHITE, 2)
    d.rect(10, 74, 220, 66, d.PANEL)
    d.center("TO", 80, d.DIM)
    known = req["to"] in rules.holders
    d.center(rules.name(req["to"])[:13], 92, d.WHITE if known else d.RED, 2)
    show_address(req["to"], 114, d.WHITE)
    d.row(146, "From", "This device")
    d.row(170, "Asset", rules.asset[:20])
    d.row(194, "Until UTC", utc(req["deadline"]))
    d.row(218, "Transfer no.", str(req["nonce"]))


# ---------------------------------------------------------------- device

class Aegis:
    def __init__(self):
        self.key = Key()
        self.rules = Rules(read_json(RULES_FILE))
        self.log = Log(self.key)
        self.pair = read_json(PAIR_FILE) if exists(PAIR_FILE) else None

    def home(self):
        d.header("AEGIS", d.PANEL)
        d.center("Ready", 66, d.WHITE, 3)
        d.center("Address of this device", 120, d.DIM)
        show_address(self.key.address, 136, d.WHITE)
        d.row(178, "Receipts", str(self.log.seq))
        d.row(202, "Network", NETWORKS[self.pair["chain"]] if self.pair else "not paired")
        d.row(226, "Register", self.pair["contract"][:8] + ".." + self.pair["contract"][-4:] if self.pair else "none")
        d.center("Waiting for a request", 274, d.AMBER)
        d.center("Research prototype, test key", 308, d.DIM)
        d.show()

    def about(self):
        return {"t": "hello", "app": "aegis", "version": 2, "address": crypto.checksum(self.key.address),
                "key": self.key.public, "receipts": self.log.seq, "last": self.log.prev,
                "rules": crypto.hexs(self.rules.hash), "asset": self.rules.asset, "pair": self.pair}

    def do_pair(self, msg):
        """Binds the device to one register. The holder confirms its address on the device."""
        chain, contract = msg.get("chain"), msg.get("contract")
        if type(chain) is not int or chain not in NETWORKS or not is_address(contract):
            raise ValueError("Unknown network or invalid register")
        wanted = {"chain": chain, "contract": contract.lower()}
        if wanted != self.pair:
            d.header("NEW REGISTER", d.AMBER)
            d.center("Approve only if you compared", 58, d.WHITE)
            d.center("this address yourself.", 72, d.WHITE)
            d.rect(10, 100, 220, 52, d.PANEL)
            d.center("REGISTER", 106, d.DIM)
            show_address(wanted["contract"], 124, d.WHITE)
            d.row(160, "Network", NETWORKS[chain])
            d.row(184, "Replaces", self.pair["contract"][:8] + ".." if self.pair else "none")
            decision = decide()
            if decision != "APPROVED":
                return {"t": "pair", "ok": False, "reason": decision}
            write_json(PAIR_FILE, wanted)
            self.pair = wanted
        return {"t": "pair", "ok": True, "pair": self.pair}

    def do_request(self, msg):
        if not self.pair:
            raise ValueError("Pair the device with a register first")
        req = parse_request(msg)
        reason = self.rules.check(req, self.key.address, self.log.used)
        if reason:
            decision, c = "BLOCKED", d.RED
        else:
            d.header("REVIEW", d.PANEL)
            show_transfer(req, self.rules)
            decision = decide()
            c = {"APPROVED": d.GREEN, "REJECTED": d.RED, "EXPIRED": d.PANEL}[decision]
            reason = {"APPROVED": "Approved by hand", "REJECTED": "Rejected by hand",
                      "EXPIRED": "No decision in time"}[decision]
        started = ticks_ms()
        d.header("SIGNING", d.PANEL)
        d.center("Writing receipt", 150, d.WHITE)
        d.show()
        approval = ""
        if decision == "APPROVED":
            approval = self.key.sign(crypto.approval_digest(
                self.pair["chain"], self.pair["contract"], self.key.address, req["to"], req["amount"],
                req["nonce"], req["deadline"], self.rules.hash))
        rec = {"asset": self.rules.asset, "from": self.key.address, "chain": self.pair["chain"],
               "contract": self.pair["contract"], "decision": decision, "reason": reason,
               "rules": crypto.hexs(self.rules.hash), "approval": approval}
        for k in ("id", "to", "amount", "nonce", "deadline"):
            rec[k] = req[k]
        rec = self.log.write(rec)
        send({"t": "result", "id": req["id"], "receipt": rec, "ms": ticks_diff(ticks_ms(), started)})
        d.header(decision, c)
        show_transfer(req, self.rules)
        d.center(reason, 254, d.WHITE)
        d.center("Signed receipt no. %d" % rec["seq"], 272, d.WHITE)
        d.center("Press a key", 296, d.AMBER)
        d.show()
        wait_key()
        return None

    def do_receipts(self):
        if self.log.seq:
            with open(LOG_FILE) as f:
                for line in f:
                    send({"t": "receipt", "receipt": json.loads(line)})
        return {"t": "end", "count": self.log.seq}

    def handle(self, line):
        """Answers one line from the computer. Malformed requests are refused without a receipt."""
        try:
            msg = json.loads(line)
            if type(msg) is not dict:
                raise ValueError("Invalid message")
            t = msg.get("t")
            if t == "hello":
                return self.about()
            if t == "pair":
                return self.do_pair(msg)
            if t == "request":
                return self.do_request(msg)
            if t == "receipts":
                return self.do_receipts()
            raise ValueError("Unknown message")
        except ValueError as e:
            return {"t": "error", "error": str(e) or "Invalid message"}


# ---------------------------------------------------------------- USB

def send(msg):
    sys.stdout.write(json.dumps(msg) + "\n")


def lines():
    """Complete lines from the computer. Overlong input is dropped, never stored."""
    import select
    poll = select.poll()
    poll.register(sys.stdin, select.POLLIN)
    line, dropping = "", False
    while True:
        while poll.poll(0):
            ch = sys.stdin.read(1)
            if ch in "\r\n":
                if line and not dropping:
                    yield line
                line, dropping = "", False
            elif len(line) >= MAX_LINE:
                line, dropping = "", True
            elif not dropping:
                line += ch
        yield None
        sleep_ms(10)


def main(source=lines):
    d.start()
    d.header("AEGIS", d.PANEL)
    d.center("Starting...", 150, d.WHITE, 2)
    d.show()
    try:
        aegis = Aegis()
    except (ValueError, KeyError, OSError) as e:
        d.header("STOPPED", d.RED)
        d.center("Key, rules or receipts damaged", 130, d.WHITE)
        d.center(str(e)[:28], 154, d.WHITE)
        d.center("Nothing will be signed", 190, d.AMBER)
        d.show()
        raise
    aegis.home()
    for line in source():
        if line:
            answer = aegis.handle(line)
            if answer:
                send(answer)
            aegis.home()


if __name__ == "__main__":
    main()
