// Interface without a device or network: request protection, serial port choice, refusals.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync } from 'node:fs';
import { request } from 'node:http';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { findPort } from '../../app/device.js';
import { AegisService, refusal } from '../../app/service.js';
import { createApp } from '../../app/server.js';
import { Store } from '../../app/store.js';

const KEY = `02${'11'.repeat(32)}`;
const hello = (more = {}) => ({ app: 'aegis', version: 2, address: `0x${'22'.repeat(20)}`, key: KEY, receipts: 0, rules: '', asset: 'X', pair: { chain: 31337, contract: '0x000000000000000000000000000000000000ae91' }, ...more });
const HOLDERS = { [`0x${'33'.repeat(20)}`]: { name: 'Holder B', country: 'CH' } };
const make = (device) => new AegisService({ device, store: new Store(mkdtempSync(join(tmpdir(), 'aegis-'))), holders: HOLDERS });

function call(port, { path = '/api/status', method = 'GET', headers = {}, body } = {}) {
  return new Promise((resolve, reject) => {
    const req = request({ host: '127.0.0.1', port, path, method, headers }, (res) => {
      let data = '';
      res.on('data', (d) => { data += d; });
      res.on('end', () => resolve({ status: res.statusCode, headers: res.headers, data }));
    });
    req.on('error', reject);
    req.end(body);
  });
}

test('only this page, with its session token, can talk to the device', async () => {
  const app = createApp({ service: make({ hello: async () => hello() }) });
  const port = await app.listen(0);
  const token = { 'X-Session-Token': app.token };
  assert.equal((await call(port)).status, 403);
  assert.equal((await call(port, { headers: { 'X-Session-Token': 'x'.repeat(app.token.length) } })).status, 403);
  assert.equal((await call(port, { headers: { ...token, Host: 'evil.example' } })).status, 421);
  assert.equal((await call(port, { headers: token })).status, 200);
  assert.equal((await call(port, { headers: token, path: '/api/pair' })).status, 405);
  assert.equal((await call(port, { headers: token, path: '/api/requests', method: 'POST', body: 'x'.repeat(20_000) })).status, 413);
  for (const path of ['/', '/easy']) {
    const page = await call(port, { path });
    assert.equal(page.status, 200);
    assert.match(page.headers['content-security-policy'], /default-src 'none'/);
    assert.ok(!page.data.includes('\u2014'), 'no em dash');
  }
  await app.close();
});

test('invalid input never reaches the device', async () => {
  const s = make({ hello: async () => hello(), request: async () => assert.fail('reached the device') });
  for (const bad of [{}, { to: '0x12', amount: '1' }, { to: `0x${'33'.repeat(20)}`, amount: '0' }, { to: `0x${'33'.repeat(20)}`, amount: '1.5' }, { to: `0x${'33'.repeat(20)}`, amount: '1', attack: 'toString' }]) await assert.rejects(s.request(bad));
});

test('an answer that the device did not sign is refused', async () => {
  const s = make({ hello: async () => hello(), request: async (r) => ({ ...r, key: KEY, sig: '0'.repeat(128), decision: 'APPROVED' }) });
  await assert.rejects(s.request({ to: `0x${'33'.repeat(20)}`, amount: '5' }));
  assert.equal(s.status().transfers.length, 0);
});

test('another device is reported and not used until accepted', async () => {
  let now = hello();
  const s = make({ hello: async () => now });
  assert.equal((await s.connect()).changed, false);
  now = hello({ key: `03${'44'.repeat(32)}` });
  assert.equal((await s.connect()).changed, true);
  await assert.rejects(s.request({ to: `0x${'33'.repeat(20)}`, amount: '5' }), /Another device/);
  assert.equal((await s.trust()).device.known, true);
});

test('the serial port is found, or the user is told what to do', () => {
  assert.equal(findPort({ AEGIS_DEVICE: '/dev/x' }), '/dev/x');
  assert.throws(() => findPort({}, () => ['null', 'cu.Bluetooth']), /No AEGIS found/);
});

test('refusals of the register are explained', () => {
  assert.match(refusal('execution reverted, data: "0x1f3e0de8"'), /signature does not match/);
  assert.match(refusal('execution reverted: WrongNonce()'), /already used/);
  assert.equal(refusal('insufficient funds for gas'), 'insufficient funds for gas');
});
