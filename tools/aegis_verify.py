"""Check AEGIS demo receipts on a computer. Needs Python 3.8+ and nothing else.

    python aegis_verify.py aegis_receipts.jsonl --key START...END

--key is the test key shown on the AEGIS home screen: its first and last 16
characters joined by "...", or the whole key. Without it, the receipts are only
checked against the key they name themselves, which a forger could replace.
"""
import argparse
import hashlib
import json
import sys

P = 2**256 - 2**32 - 977
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
G = (0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
     0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8)
FIELDS = ("version", "seq", "request", "asset", "sender", "receiver", "amount",
          "decision", "reason", "policy", "prev", "key")


def add(a, b):
    if a is None or b is None:
        return a or b
    if a[0] == b[0]:
        if (a[1] + b[1]) % P == 0:
            return None
        m = 3 * a[0] * a[0] * pow(2 * a[1], P - 2, P)
    else:
        m = (b[1] - a[1]) * pow(b[0] - a[0], P - 2, P)
    x = (m * m - a[0] - b[0]) % P
    return x, (m * (a[0] - x) - a[1]) % P


def multiply(k, point):
    out = None
    while k:
        if k & 1:
            out = add(out, point)
        point = add(point, point)
        k >>= 1
    return out


def point(key):
    if len(key) != 66 or key[:2] not in ("02", "03"):
        raise ValueError("bad public key")
    x = int(key[2:], 16)
    y = pow(x**3 + 7, (P + 1) // 4, P)
    if x >= P or (y * y - x**3 - 7) % P:
        raise ValueError("key is not on the curve")
    return x, y if y % 2 == int(key[:2], 16) % 2 else P - y


def valid(key, message, sig):
    if len(sig) != 128:
        return False
    r, s = int(sig[:64], 16), int(sig[64:], 16)
    if not (0 < r < N and 0 < s <= N // 2):
        return False
    e, w = int.from_bytes(hashlib.sha256(message).digest(), "big"), pow(s, N - 2, N)
    q = add(multiply(e * w % N, G), multiply(r * w % N, point(key)))
    return q is not None and q[0] % N == r


def verify(rows, trusted=None):
    """Return the checked receipts, or raise ValueError at the first fault."""
    prev, key, out = "0" * 64, None, []
    for n, row in enumerate(rows, 1):
        try:
            rec = json.loads(row)
            if set(rec) != set(FIELDS) | {"sig"}:
                raise ValueError("wrong fields")
            if any("\n" in str(v) for v in rec.values()):
                raise ValueError("line break in a field")
            if rec["seq"] != n or rec["prev"] != prev:
                raise ValueError("chain broken: a receipt was removed, added or reordered")
            key = key or rec["key"]
            if rec["key"] != key:
                raise ValueError("signed with a different key")
            if trusted:
                start, _, end = trusted.partition("...")
                if not (key.startswith(start) and key.endswith(end)) or len(start + end) < 32:
                    raise ValueError("key does not match the one on the device")
            text = "\n".join(f"{k}={rec[k]}" for k in FIELDS)
            if not valid(key, text.encode(), rec["sig"]):
                raise ValueError("signature is wrong: the receipt was changed")
        except (ValueError, KeyError, TypeError) as e:
            raise ValueError(f"Receipt {n}: {e}") from None
        prev = hashlib.sha256((text + "\nsig=" + rec["sig"]).encode()).hexdigest()
        out.append(rec)
    if not out:
        raise ValueError("No receipts in this file")
    return out


def main():
    a = argparse.ArgumentParser(description="Check AEGIS demo receipts")
    a.add_argument("file")
    a.add_argument("--key", help="test key shown on the AEGIS home screen")
    a = a.parse_args()
    try:
        with open(a.file, encoding="utf-8") as f:
            recs = verify([r for r in f if r.strip()], a.key)
    except (OSError, ValueError) as e:
        sys.exit(f"FAILED. {e}")
    for r in recs:
        print(f'{r["seq"]:>4}  {r["decision"]:<9} {r["request"]:<8} {r["amount"]:>6}  '
              f'{r["sender"]} -> {r["receiver"]}  ({r["reason"]})')
    print(f"\nOK. {len(recs)} receipts, unchanged and in order.")
    print(f'Last receipt is no. {recs[-1]["seq"]}: compare it with the device, '
          "since missing receipts at the end can't be detected here.")
    if not a.key:
        print(f'Key NOT checked. Compare it with the device: {recs[0]["key"]}')


if __name__ == "__main__":
    main()
