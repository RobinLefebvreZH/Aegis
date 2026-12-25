import { test } from 'node:test';
import assert from 'node:assert/strict';
import { generateKeyPairSync, sign } from 'node:crypto';
import { FIELDS, receiptHash, receiptText, signatureValid, verifyReceipts } from '../src/receipts.js';
import { ATTACKS, INSIDER, tamper } from '../src/attacks.js';

const N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141n;
const { privateKey, publicKey } = generateKeyPairSync('ec', { namedCurve: 'secp256k1' });
const jwk = publicKey.export({ format: 'jwk' });
const hex = (b64) => Buffer.from(b64, 'base64url').toString('hex').padStart(64, '0');
const KEY = `${parseInt(hex(jwk.y).slice(-1), 16) % 2 ? '03' : '02'}${hex(jwk.x)}`;

function seal(rec) {
  const raw = sign('sha256', Buffer.from(receiptText(rec)), { key: privateKey, dsaEncoding: 'ieee-p1363' }).toString('hex');
  const s = BigInt(`0x${raw.slice(64)}`);
  return { ...rec, sig: raw.slice(0, 64) + (s > N / 2n ? N - s : s).toString(16).padStart(64, '0') };
}
function chain(n) {
  const out = [];
  for (let seq = 1; seq <= n; seq += 1) {
    const rec = Object.fromEntries(FIELDS.map((k) => [k, 'x']));
    out.push(seal({ ...rec, seq, amount: 100 + seq, prev: out.length ? receiptHash(out.at(-1)) : '0'.repeat(64), key: KEY }));
  }
  return out;
}

test('a genuine chain of receipts is accepted', () => {
  assert.equal(verifyReceipts(chain(4), KEY).length, 4);
  assert.equal(verifyReceipts(chain(1)).length, 1);
});

test('every change to a receipt or to the chain is detected', () => {
  const c = chain(4);
  const change = (i, more) => c.map((r, j) => (j === i ? { ...r, ...more } : r));
  for (const field of FIELDS.filter((f) => !['seq', 'prev', 'key'].includes(f))) assert.throws(() => verifyReceipts(change(1, { [field]: 'y' }), KEY), /signature is wrong/, field);
  assert.throws(() => verifyReceipts(change(0, { note: 'x' }), KEY), /wrong fields/);
  assert.throws(() => verifyReceipts(change(0, { reason: 'x\nkey=y' }), KEY), /line break/);
  assert.throws(() => verifyReceipts([c[0], c[2], c[3]], KEY), /chain broken/);
  assert.throws(() => verifyReceipts([c[1], c[0]], KEY), /chain broken/);
  assert.throws(() => verifyReceipts(c, `02${'0'.repeat(63)}1`), /different key/);
  assert.throws(() => verifyReceipts([null], KEY), /wrong fields/);
  assert.throws(() => verifyReceipts([], KEY), /No receipts/);
});

test('the second valid form of a signature and malformed ones are refused', () => {
  const [r] = chain(1);
  const s = N - BigInt(`0x${r.sig.slice(64)}`);
  assert.equal(signatureValid(r), true);
  assert.equal(signatureValid({ ...r, sig: r.sig.slice(0, 64) + s.toString(16).padStart(64, '0') }), false);
  assert.equal(signatureValid({ ...r, sig: '00' }), false);
  assert.equal(signatureValid({ ...r, sig: '0'.repeat(128) }), false);
});

test('attacks change only what they announce', () => {
  const req = Object.freeze({ id: 'R-1', to: '0xb', amount: 250, nonce: 3, deadline: 9 });
  assert.deepEqual(tamper('none', req), req);
  assert.deepEqual(tamper('after', req), req);
  assert.deepEqual(tamper('insider', req), { ...req, to: INSIDER });
  assert.deepEqual(tamper('amount', req), { ...req, amount: 990 });
  assert.deepEqual(Object.keys(ATTACKS), ['none', 'stranger', 'insider', 'amount', 'after']);
  assert.throws(() => tamper('constructor', req), /Unknown attack/);
});
