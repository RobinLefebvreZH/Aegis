"""Run with: python -m unittest discover tests"""
import json
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "firmware"), str(ROOT / "tools")]


class Pin:
    OUT = IN = PULL_UP = 0
    level = {}

    def __init__(self, n, *args, value=None):
        self.n = n
        Pin.level[n] = 1 if value is None else value

    def __call__(self, v=None):
        if v is None:
            return Pin.level[self.n]
        Pin.level[self.n] = v


class Anything:
    def __init__(self, *args, **kw):
        pass

    def __getattr__(self, name):
        return lambda *a, **k: None


sys.modules["machine"] = types.SimpleNamespace(Pin=Pin, SPI=Anything)
sys.modules["framebuf"] = types.SimpleNamespace(FrameBuffer=Anything, RGB565=0, MONO_HLSB=0)
time.sleep_ms = time.ticks_ms = time.ticks_diff = None

import aegis_demo as demo  # noqa: E402
import aegis_verify as checker  # noqa: E402

APPROVE, REJECT = 14, 13


class Rules(unittest.TestCase):
    def check(self, used=(), **change):
        return demo.check(dict(demo.samples(1)[0], **change), set(used))

    def test_rules(self):
        self.assertIsNone(self.check())
        self.assertIsNone(self.check(amount=1000))
        self.assertEqual(self.check(amount=1001), "Amount over limit")
        self.assertEqual(self.check(used=["D1-1"]), "Request already used")
        self.assertEqual(self.check(asset="OTHER"), "Unknown asset")
        self.assertEqual(self.check(sender="Holder X"), "Sender not eligible")
        self.assertEqual(self.check(receiver="Holder X"), "Receiver not eligible")
        self.assertEqual(self.check(receiver="Holder C"), "Country not allowed")
        for bad in (0, -5, 1.5, "250", True, None):
            self.assertEqual(self.check(amount=bad), "Invalid amount")


class Decisions(unittest.TestCase):
    def decide(self, keys):
        """keys(ms) gives the pressed pins at that time."""
        clock = [0]

        def move(ms=0):
            clock[0] += ms
            down = keys(clock[0])
            for pin in (APPROVE, REJECT):
                Pin.level[pin] = 0 if pin in down else 1
        demo.sleep_ms = move
        demo.ticks_ms = lambda: clock[0]
        demo.ticks_diff = lambda a, b: a - b
        move()
        return demo.review(demo.samples(1)[0])

    def test_hold_approves(self):
        self.assertEqual(self.decide(lambda t: {APPROVE} if 100 < t < 1800 else set()), "APPROVED")

    def test_short_press_does_not_approve(self):
        self.assertEqual(self.decide(lambda t: {APPROVE} if 100 < t < 1500 else set()), "EXPIRED")

    def test_two_short_presses_do_not_add_up(self):
        self.assertEqual(self.decide(
            lambda t: {APPROVE} if 100 < t < 1100 or 1200 < t < 2200 else set()), "EXPIRED")

    def test_reject_wins(self):
        self.assertEqual(self.decide(
            lambda t: {APPROVE, REJECT} if t > 900 else {APPROVE} if t > 100 else set()), "REJECTED")

    def test_key_stuck_from_before_does_not_count(self):
        self.assertEqual(self.decide(lambda t: {APPROVE}), "EXPIRED")

    def test_no_decision_expires(self):
        self.assertEqual(self.decide(lambda t: set()), "EXPIRED")


class Receipts(unittest.TestCase):
    def setUp(self):
        self.old, self.dir = os.getcwd(), tempfile.TemporaryDirectory()
        os.chdir(self.dir.name)
        self.log = demo.Log()
        for req in demo.samples(1):
            reason = demo.check(req, self.log.used)
            self.log.write(req, "BLOCKED" if reason else "APPROVED", reason or "Approved by hand")
        self.rows = Path(demo.LOG_FILE).read_text().splitlines()

    def tearDown(self):
        os.chdir(self.old)
        self.dir.cleanup()

    def edit(self, n, **change):
        rows = list(self.rows)
        rows[n] = json.dumps(dict(json.loads(rows[n]), **change))
        return rows

    def test_known_signature(self):
        self.assertEqual(
            demo.sign(1, b"Satoshi Nakamoto"),
            "934b1ea10a4b3c1757e2b0c017d0b6143ce3c9a7e6a4a49860d7a6ab210ee3d8"
            "2442ce9d2b916064108014783e923ec36b49743e2ffa1c4496f01a512aafd9e5")

    def test_valid_log(self):
        key = self.log.public
        self.assertEqual(len(checker.verify(self.rows, key[:16] + "..." + key[-16:])), 6)

    def test_replay_is_blocked(self):
        self.assertEqual(json.loads(self.rows[4])["reason"], "Request already used")

    def test_changes_are_caught(self):
        r = self.rows
        for rows in (self.edit(0, amount=999), self.edit(1, decision="APPROVED"),
                     self.edit(2, sig="0" * 128), self.edit(0, note="x"),
                     self.edit(0, reason="a\nkey=b"), r[:1] + r[2:], [r[1], r[0]] + r[2:], []):
            with self.assertRaises(ValueError):
                checker.verify(rows)

    def test_wrong_key_is_caught(self):
        with self.assertRaises(ValueError):
            checker.verify(self.rows, "02" + "0" * 64)

    def test_restart_continues_the_chain(self):
        again = demo.Log()
        self.assertEqual((again.seq, again.prev, again.used, again.batch),
                         (6, self.log.prev, self.log.used, 2))

    def test_damaged_log_stops_the_device(self):
        Path(demo.LOG_FILE).write_text("\n".join(self.rows[1:]) + "\n")
        with self.assertRaises(ValueError):
            demo.Log()


if __name__ == "__main__":
    unittest.main()
