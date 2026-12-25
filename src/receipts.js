// SPDX-License-Identifier: Apache-2.0
// Checks the signed receipts of an AEGIS device: signature (ECDSA on secp256k1 over SHA-256, from
// Node.js), order and completeness of the chain, and the device's key. No private key is involved.

import { createHash, createPublicKey, verify } from 'node:crypto';

export const FIELDS = Object.freeze(['version', 'seq', 'id', 'asset', 'from', 'to', 'amount', 'nonce', 'deadline', 'chain',
  'contract', 'decision', 'reason', 'rules', 'approval', 'prev', 'key']);
const N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141n;
const P = 2n ** 256n - 2n ** 32n - 977n;

function power(base, exp) {
  let out = 1n;
  for (let b = base % P, e = exp; e; e >>= 1n) { if (e & 1n) out = (out * b) % P; b = (b * b) % P; }
  return out;
}

// Node.js imports a public key by its two coordinates, so the compressed form is expanded first.
function publicKey(key) {
  if (!/^0[23][0-9a-f]{64}$/.test(key)) throw new Error('invalid public key');
  const x = BigInt(`0x${key.slice(2)}`);
  let y = power(x ** 3n + 7n, (P + 1n) / 4n);
  if (x >= P || (y * y - x ** 3n - 7n) % P !== 0n) throw new Error('public key is not on the curve');
  if ((y & 1n) !== BigInt(key[1]) - 2n) y = P - y;
  const b64 = (n) => Buffer.from(n.toString(16).padStart(64, '0'), 'hex').toString('base64url');
  return createPublicKey({ key: { kty: 'EC', crv: 'secp256k1', x: b64(x), y: b64(y) }, format: 'jwk' });
}

export const receiptText = (rec) => FIELDS.map((k) => `${k}=${rec[k]}`).join('\n');
export const receiptHash = (rec) => createHash('sha256').update(`${receiptText(rec)}\nsig=${rec.sig}`).digest('hex');

export function signatureValid(rec) {
  if (!/^[0-9a-f]{128}$/.test(rec.sig) || BigInt(`0x${rec.sig.slice(64)}`) > N / 2n) return false;
  return verify('sha256', Buffer.from(receiptText(rec)), { key: publicKey(rec.key), dsaEncoding: 'ieee-p1363' }, Buffer.from(rec.sig, 'hex'));
}

// Throws at the first fault. `key` is the device's public key, known from pairing; without it, the
// receipts are only consistent with the key they name themselves, which a forger could replace.
export function verifyReceipts(receipts, key) {
  if (!receipts.length) throw new Error('No receipts');
  const expected = [...FIELDS, 'sig'].sort().join();
  let prev = '0'.repeat(64);
  receipts.forEach((rec, i) => {
    const fail = (why) => { throw new Error(`Receipt ${i + 1}: ${why}`); };
    if (rec === null || typeof rec !== 'object' || Object.keys(rec).sort().join() !== expected) fail('wrong fields');
    if (Object.values(rec).some((v) => /[\r\n]/.test(String(v)))) fail('line break in a field');
    if (rec.seq !== i + 1 || rec.prev !== prev) fail('chain broken: a receipt was removed, added or reordered');
    if (rec.key !== (key ?? receipts[0].key)) fail('signed with a different key');
    let ok = false;
    try { ok = signatureValid(rec); } catch (err) { fail(err.message); }
    if (!ok) fail('signature is wrong: the receipt was changed');
    prev = receiptHash(rec);
  });
  return receipts;
}
