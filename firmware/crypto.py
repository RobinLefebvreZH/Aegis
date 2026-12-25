# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Robin Lefebvre. See NOTICE and TERMS.md.
#
# Keccak-256, SHA-256 helpers and ECDSA on secp256k1 with RFC 6979 nonces, in plain Python for
# MicroPython, which provides neither Keccak nor secp256k1. Checked against published vectors and
# independent libraries in test/firmware. NOT constant-time: test keys only.

import hashlib
from binascii import hexlify, unhexlify

P = 2**256 - 2**32 - 977
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
GX = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798
GY = 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8


def sha256(data):
    return hashlib.sha256(data).digest()


def hexs(data):
    return hexlify(data).decode()


def unhex(text):
    return unhexlify(text[2:] if text[:2] == "0x" else text)


def to_int(data):
    return int(hexs(data), 16)


def word(n):
    """A number as 32 bytes, as Ethereum's ABI encodes it."""
    return unhexlify("%064x" % n)


# ---------------------------------------------------------------- Keccak-256 (Ethereum's variant)

M64 = 0xFFFFFFFFFFFFFFFF
ROT = (0, 1, 62, 28, 27, 36, 44, 6, 55, 20, 3, 10, 43, 25, 39, 41, 45, 15, 21, 8, 18, 2, 61, 56, 14)


def _round_constants():
    out, r = [], 1
    for _ in range(24):
        c = 0
        for j in range(7):
            if r & 1:
                c |= 1 << ((1 << j) - 1)
            r = (r << 1) ^ (0x171 if r & 0x80 else 0)
        out.append(c)
    return out


RC = _round_constants()


def _permute(a):
    for rc in RC:
        c = [a[x] ^ a[x + 5] ^ a[x + 10] ^ a[x + 15] ^ a[x + 20] for x in range(5)]
        for x in range(5):
            n = c[(x + 1) % 5]
            d = c[(x + 4) % 5] ^ (((n << 1) | (n >> 63)) & M64)
            for y in range(0, 25, 5):
                a[x + y] ^= d
        b = [0] * 25
        for x in range(5):
            for y in range(5):
                v, s = a[x + 5 * y], ROT[x + 5 * y]
                b[y + 5 * ((2 * x + 3 * y) % 5)] = ((v << s) | (v >> (64 - s))) & M64
        for y in range(0, 25, 5):
            for x in range(5):
                a[x + y] = b[x + y] ^ (~b[(x + 1) % 5 + y] & M64 & b[(x + 2) % 5 + y])
        a[0] ^= rc


def keccak256(data):
    block = bytearray(data)
    block.append(1)
    while len(block) % 136:
        block.append(0)
    block[-1] |= 0x80
    a = [0] * 25
    for start in range(0, len(block), 136):
        for i in range(17):
            a[i] ^= int.from_bytes(block[start + 8 * i:start + 8 * i + 8], "little")
        _permute(a)
    return b"".join([a[i].to_bytes(8, "little") for i in range(4)])


# ---------------------------------------------------------------- secp256k1

def inverse(a, m):
    r0, r1, s0, s1 = m, a % m, 0, 1
    while r1:
        q = r0 // r1
        r0, r1 = r1, r0 - q * r1
        s0, s1 = s1, s0 - q * s1
    return s0 % m


def _double(p):
    x, y, z = p
    if not z:
        return p
    a = y * y % P
    b = 4 * x * a % P
    c = 3 * x * x % P
    x3 = (c * c - 2 * b) % P
    return x3, (c * (b - x3) - 8 * a * a) % P, 2 * y * z % P


def _add(p, q):
    if not p[2]:
        return q
    if not q[2]:
        return p
    z1, z2 = p[2] * p[2] % P, q[2] * q[2] % P
    u1, u2 = p[0] * z2 % P, q[0] * z1 % P
    s1, s2 = p[1] * z2 * q[2] % P, q[1] * z1 * p[2] % P
    if u1 == u2:
        return _double(p) if s1 == s2 else (0, 1, 0)
    h, r = (u2 - u1) % P, (s2 - s1) % P
    hh = h * h % P
    hhh, v = h * hh % P, u1 * hh % P
    x3 = (r * r - hhh - 2 * v) % P
    return x3, (r * (v - x3) - s1 * hhh) % P, h * p[2] * q[2] % P


def multiply(k):
    """k times the generator, as affine coordinates."""
    out = (0, 1, 0)
    for bit in "{:0256b}".format(k):
        out = _double(out)
        if bit == "1":
            out = _add(out, (GX, GY, 1))
    zi = inverse(out[2], P)
    zz = zi * zi % P
    return out[0] * zz % P, out[1] * zz * zi % P


def _hmac(key, msg):
    key = key + bytes(64 - len(key))
    return sha256(bytes([b ^ 0x5C for b in key]) + sha256(bytes([b ^ 0x36 for b in key]) + msg))


def sign(secret, digest):
    """(v, r, s) for a 32-byte digest, with s in the lower half as Ethereum requires."""
    e = to_int(digest)
    seed = word(secret) + word(e % N)
    v, k = b"\x01" * 32, b"\x00" * 32
    for step in (b"\x00", b"\x01"):
        k = _hmac(k, v + step + seed)
        v = _hmac(k, v)
    while True:
        v = _hmac(k, v)
        nonce = to_int(v)
        if 0 < nonce < N:
            x, y = multiply(nonce)
            s = inverse(nonce, N) * (e + x * secret) % N
            if x < N and s:
                odd = y & 1
                if s > N // 2:
                    s, odd = N - s, odd ^ 1
                return 27 + odd, word(x), word(s)
        k = _hmac(k, v + b"\x00")
        v = _hmac(k, v)


def address(x, y):
    return "0x" + hexs(keccak256(word(x) + word(y))[12:])


def checksum(addr):
    """EIP-55 spelling of an address: mixed case that reveals typing errors."""
    low = addr[2:].lower()
    h = hexs(keccak256(low.encode()))
    return "0x" + "".join([c.upper() if int(h[i], 16) > 7 else c for i, c in enumerate(low)])


# ---------------------------------------------------------------- EIP-712

# keccak256 of the type strings, written out in contracts/AegisRegister.sol
DOMAIN_TYPE = unhex("8b73c3c69bb8fe3d512ecc4cf759cc79239f7b179b0ffacaa9a75d522b39400f")
APPROVAL_TYPE = unhex("c6e8b8a3aeee776d6031504b13fdf35eb73c92c55bbf66f083a7c1bae207180c")
DOMAIN_NAME = unhex("6c9b587b1347afbac69f4c66c7760ba2b67ef9d1e49e7dfb45b1e09eead8ed50")
DOMAIN_VERSION = unhex("c89efdaa54c0f20c7adf612882df0950f5a951637e0307cdcb4c672f298b8bc6")


def approval_digest(chain_id, contract, sender, receiver, amount, nonce, deadline, rules):
    """The digest AegisRegister.approvalDigest computes for the same transfer."""
    domain = keccak256(DOMAIN_TYPE + DOMAIN_NAME + DOMAIN_VERSION + word(chain_id) + word(int(contract, 16)))
    approval = keccak256(APPROVAL_TYPE + word(int(sender, 16)) + word(int(receiver, 16)) + word(amount)
                         + word(nonce) + word(deadline) + rules)
    return keccak256(b"\x19\x01" + domain + approval)
