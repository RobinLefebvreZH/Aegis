"""Firmware tests with simulated hardware. Run with: npm run test:firmware"""
import json
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "firmware"))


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
time.sleep_ms = time.ticks_ms = time.ticks_diff = lambda *a: 0

import crypto  # noqa: E402
import display  # noqa: E402
import main as fw  # noqa: E402

APPROVE, REJECT = 14, 13
B = "0xD629Fe69B0a3B8Fce5f190f690B3E8E81179cBf9"
C = "0x94620CC4104Bb58dc74Eb3cAe43f1A2F31c30A60"
D = "0x00000000000000000000000000000000000000D1"
REGISTER = "0x5FbDB2315678afecb367f032d93F642f64180aa3"


class Crypto(unittest.TestCase):
    def test_keccak(self):
        for data, want in ((b"", "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"),
                           (b"abc", "4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45")):
            self.assertEqual(crypto.hexs(crypto.keccak256(data)), want)

    def test_type_hashes_match_the_contract(self):
        source = (ROOT / "contracts" / "AegisRegister.sol").read_text()
        for text, value in (
                ("EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)", crypto.DOMAIN_TYPE),
                ("TransferApproval(address from,address to,uint256 amount,uint256 nonce,uint256 deadline,bytes32 rules)", crypto.APPROVAL_TYPE),
                ("AEGIS Register", crypto.DOMAIN_NAME), ("1", crypto.DOMAIN_VERSION)):
            self.assertIn('"%s"' % text, source)
            self.assertEqual(crypto.keccak256(text.encode()), value)

    def test_known_signature(self):
        """RFC 6979 nonce on secp256k1, a vector used by several Bitcoin libraries."""
        v, r, s = crypto.sign(1, crypto.sha256(b"Satoshi Nakamoto"))
        self.assertEqual(crypto.hexs(r), "934b1ea10a4b3c1757e2b0c017d0b6143ce3c9a7e6a4a49860d7a6ab210ee3d8")
        self.assertEqual(crypto.hexs(s), "2442ce9d2b916064108014783e923ec36b49743e2ffa1c4496f01a512aafd9e5")

    def test_addresses(self):
        self.assertEqual(crypto.address(*crypto.multiply(1)), "0x7e5f4552091a69125d5dfcb7b8c2659029395bdf")
        for a in (B, C, REGISTER, "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed"):
            self.assertEqual(crypto.checksum(a.lower()), a)

    def test_vector_for_the_contract(self):
        """vector.json is checked by the contract tests, so firmware and contract cannot drift apart."""
        rules = crypto.sha256(b"synthetic rules")
        sender = crypto.address(*crypto.multiply(1))
        digest = crypto.approval_digest(31337, REGISTER, sender, B, 250, 7, 1_800_000_000, rules)
        v, r, s = crypto.sign(1, digest)
        now = {"chainId": 31337, "contract": REGISTER, "from": sender, "to": B, "amount": 250, "nonce": 7,
               "deadline": 1_800_000_000, "rules": "0x" + crypto.hexs(rules), "digest": "0x" + crypto.hexs(digest),
               "v": v, "r": "0x" + crypto.hexs(r), "s": "0x" + crypto.hexs(s)}
        file = Path(__file__).with_name("vector.json")
        if "UPDATE_VECTOR" in os.environ:
            file.write_text(json.dumps(now, indent=2) + "\n")
        self.assertEqual(json.loads(file.read_text()), now)


class Device(unittest.TestCase):
    def setUp(self):
        self.old, self.dir = os.getcwd(), tempfile.TemporaryDirectory()
        os.chdir(self.dir.name)
        Path(fw.RULES_FILE).write_text((ROOT / "firmware" / fw.RULES_FILE).read_text())
        self.sent, self.clock, self.n = [], 0, 0
        fw.send = self.sent.append
        self.press(lambda t: {APPROVE} if 100 < t < 1800 else set())
        self.aegis = fw.Aegis()
        self.say(t="pair", chain=31337, contract=REGISTER)

    def tearDown(self):
        os.chdir(self.old)
        self.dir.cleanup()

    def press(self, keys):
        """keys(ms) gives the pressed keys, counted from the start of each decision."""
        begin = [0]

        def move(ms=0):
            self.clock += ms
            down = keys(self.clock - begin[0])
            for pin in (APPROVE, REJECT):
                Pin.level[pin] = 0 if pin in down else 1
        fw.sleep_ms = move
        fw.ticks_ms = lambda: self.clock
        fw.ticks_diff = lambda a, b: a - b
        real = Device.decide

        def decide():
            begin[0] = self.clock
            move()
            return real()
        fw.decide = decide
        fw.wait_key = lambda: None

    decide = staticmethod(fw.decide)

    def say(self, **msg):
        return self.aegis.handle(json.dumps(msg))

    def request(self, **change):
        self.n += 1
        msg = dict({"t": "request", "id": "R-%d" % self.n, "to": B, "amount": 250, "nonce": 0,
                    "deadline": 1_800_000_000}, **change)
        answer = self.aegis.handle(json.dumps(msg))
        return answer if answer else self.sent[-1]["receipt"]

    def test_approval_is_signed_for_exactly_what_was_shown(self):
        r = self.request()
        self.assertEqual((r["decision"], r["to"], r["amount"]), ("APPROVED", B.lower(), 250))
        digest = crypto.approval_digest(31337, REGISTER, self.aegis.key.address, B, 250, 0, 1_800_000_000,
                                        self.aegis.rules.hash)
        self.assertEqual(r["approval"], self.aegis.key.sign(digest))

    def test_rules(self):
        for change, reason in (({"to": "0x" + "ab" * 20}, "Receiver not eligible"), ({"to": C}, "Country not allowed"),
                               ({"amount": 1001}, "Amount over limit"), ({"to": self.aegis.key.address}, "Receiver is this device")):
            r = self.request(**change)
            self.assertEqual((r["decision"], r["reason"], r["approval"]), ("BLOCKED", reason, ""))
        self.assertEqual(self.request(amount=1000)["decision"], "APPROVED")

    def test_same_request_twice(self):
        self.assertEqual(self.request(id="X")["decision"], "APPROVED")
        self.assertEqual(self.request(id="X")["reason"], "Request already used")

    def test_keys(self):
        for keys, want in (
                (lambda t: {APPROVE} if 100 < t < 1500 else set(), "EXPIRED"),
                (lambda t: {APPROVE} if 100 < t < 1100 or 1200 < t < 2200 else set(), "EXPIRED"),
                (lambda t: {APPROVE, REJECT} if t > 900 else {APPROVE} if t > 100 else set(), "REJECTED"),
                (lambda t: {APPROVE}, "EXPIRED"), (lambda t: set(), "EXPIRED"),
                (lambda t: {REJECT} if 100 < t < 200 else set(), "REJECTED")):
            self.press(keys)
            r = self.request()
            self.assertEqual((r["decision"], r["approval"]), (want, ""))

    def test_malformed_requests_change_nothing(self):
        before = self.aegis.log.seq
        for change in ({"amount": 0}, {"amount": -1}, {"amount": True}, {"amount": 1.5}, {"amount": "250"}, {"amount": 10**12},
                       {"to": "0x12"}, {"to": None}, {"to": "0x" + "zz" * 20}, {"id": ""}, {"id": "a\nb"}, {"id": 5},
                       {"id": "x" * 25}, {"nonce": -1}, {"nonce": None}, {"deadline": 0}, {"deadline": 10**12}):
            self.assertEqual(self.request(**change)["t"], "error", change)
        for line in ("", "x", "[]", "5", "null", '{"t":"sign"}', '{"t":["hello"]}', '{"t":"pair","chain":[1]}',
                     '{"t":"pair","chain":1,"contract":"%s"}' % REGISTER):
            self.assertEqual(self.aegis.handle(line)["t"], "error", line)
        self.assertEqual(self.aegis.log.seq, before)

    def test_pairing_needs_the_approve_key(self):
        other = "0x" + "11" * 20
        self.press(lambda t: {REJECT} if t > 100 else set())
        self.assertFalse(self.say(t="pair", chain=31337, contract=other)["ok"])
        self.assertEqual(self.aegis.pair["contract"], REGISTER.lower())
        self.assertTrue(self.say(t="pair", chain=31337, contract=REGISTER)["ok"])
        os.remove(fw.PAIR_FILE)
        self.assertEqual(fw.Aegis().handle('{"t":"request"}')["error"], "Pair the device with a register first")

    def test_restart_continues_the_chain(self):
        self.request()
        self.request(to=C)
        again = fw.Aegis()
        self.assertEqual((again.log.seq, again.log.prev, again.log.used), (2, self.aegis.log.prev, {"R-1", "R-2"}))
        self.assertEqual(again.key.address, self.aegis.key.address)

    def test_damaged_state_stops_the_device(self):
        self.request()
        self.request()
        rows = Path(fw.LOG_FILE).read_text().splitlines()
        Path(fw.LOG_FILE).write_text(rows[1] + "\n")
        with self.assertRaises(ValueError):
            fw.Aegis()
        Path(fw.LOG_FILE).write_text("\n".join(rows) + "\n")
        os.remove(fw.KEY_FILE)
        with self.assertRaises(ValueError):
            fw.Aegis()

    def test_answers_never_contain_the_key(self):
        secret = "%064x" % self.aegis.key.secret
        self.request()
        answers = [self.say(t="hello"), self.say(t="receipts"), self.say(t="pair", chain=31337, contract=REGISTER)]
        self.assertNotIn(secret, json.dumps(answers + self.sent))


if __name__ == "__main__":
    unittest.main()
