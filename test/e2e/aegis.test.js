// The whole chain without hardware: the real firmware in the simulator, the serial link, the
// workflow of the interface and AegisRegister on a local chain (Foundry's anvil). Needs Python 3
// and Foundry. Keys are created for each run.

import { after, before, test } from 'node:test';
import assert from 'node:assert/strict';
import { execFileSync, spawn } from 'node:child_process';
import { mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Cast } from '../../app/cast.js';
import { Device } from '../../app/device.js';
import { AegisService } from '../../app/service.js';
import { Store } from '../../app/store.js';
import { verifyReceipts } from '../../src/receipts.js';
import { startSimulator } from './simulator.js';

const RPC = 'http://127.0.0.1:18545';
const { holders } = JSON.parse(readFileSync('firmware/aegis_rules.json', 'utf8'));
const B = '0xd629fe69b0a3b8fce5f190f690b3e8e81179cbf9';
const D = '0x00000000000000000000000000000000000000d1';
let anvil; let sim; let service; let device; let cast; let contract; let port;

const forge = (args, env = {}) => execFileSync('forge', args, { env: { ...process.env, ...env, SEPOLIA_RPC_URL: RPC }, encoding: 'utf8' });
const shares = async (name) => (await service.balances()).find((b) => b.name === name).shares;

before(async () => {
  anvil = spawn('anvil', ['--port', '18545', '--silent'], { stdio: 'ignore' });
  for (let i = 0; ; i += 1) {
    try { execFileSync('cast', ['block-number', '--rpc-url', RPC], { stdio: 'pipe' }); break; } catch (err) { if (i > 50) throw err; await new Promise((r) => { setTimeout(r, 100); }); }
  }
  const dir = mkdtempSync(join(tmpdir(), 'aegis-keys-'));
  const passwordFile = join(dir, 'password');
  writeFileSync(passwordFile, 'local test only', { mode: 0o600 });
  // Throwaway account: the password protects nothing and the folder is temporary.
  execFileSync('cast', ['wallet', 'new', dir, 'issuer', '--unsafe-password', 'local test only'], { stdio: 'pipe' });
  const made = execFileSync('cast', ['wallet', 'address', '--keystore', join(dir, 'issuer'), '--password-file', passwordFile], { encoding: 'utf8' }).trim();
  execFileSync('cast', ['rpc', 'anvil_setBalance', made, '0xde0b6b3a7640000', '--rpc-url', RPC]);

  sim = startSimulator();
  port = await sim.path();
  device = new Device({ path: port });
  const { address } = await device.hello();
  const out = forge(['script', 'script/Deploy.s.sol', '--rpc-url', RPC, '--keystore', join(dir, 'issuer'), '--password-file', passwordFile, '--sender', made, '--broadcast', ...(process.env.FORGE_ARGS?.split(' ') ?? [])], { DEVICE_ADDRESS: address });
  contract = out.match(/AegisRegister (0x[0-9a-fA-F]{40})/)[1];

  cast = new Cast({ rpcUrl: RPC, passwordFiles: { issuer: passwordFile }, keystoreDir: dir });
  service = new AegisService({ device, store: new Store(mkdtempSync(join(tmpdir(), 'aegis-ui-'))), holders, chain: { cast, account: 'issuer', contract, chainId: 31337 } });
}, { timeout: 120_000 });

after(() => { sim?.stop(); anvil?.kill('SIGKILL'); setTimeout(() => process.exit(process.exitCode ?? 0), 200).unref?.(); });

test('pairing shows the register on the device and needs the approve key', async () => {
  assert.equal((await service.connect()).device.paired, false);
  await assert.rejects(service.request({ to: B, amount: '250' }), /Pair the device/);
  const answer = service.pair();
  const seen = await sim.press('a', 'NEW REGISTER');
  const shown = contract.toLowerCase();
  assert.ok(seen.toLowerCase().includes(shown.slice(0, 21)) && seen.toLowerCase().includes(shown.slice(21)));
  assert.equal((await answer).device.paired, true);
});

test('an honest transfer is approved, executed once and moves the shares', async () => {
  const answer = service.request({ to: B, amount: '250' });
  const seen = await sim.press('a');
  assert.match(seen, /250 shares/);
  assert.match(seen, /Holder B/);
  const r = await answer;
  assert.deepEqual([r.decision, r.differs], ['APPROVED', []]);
  assert.match((await service.submit(r.id)).tx, /^0x[0-9a-f]{64}$/);
  assert.deepEqual([await shares('AEGIS device'), await shares('Holder B')], [750, 250]);
  assert.match((await service.submit(r.id)).blocked, /Already submitted/);
});

test('a hacked computer cannot hide another receiver or amount from the device', async () => {
  for (const [attack, onScreen] of [['insider', /Holder D/], ['amount', /990 shares/]]) {
    const answer = service.request({ to: B, amount: '250', attack });
    assert.match(await sim.press('r'), onScreen);
    const r = await answer;
    assert.equal(r.decision, 'REJECTED');
    assert.equal(r.differs.length, 1);
    assert.match((await service.submit(r.id)).blocked, /Not approved/);
  }
  const r = await service.request({ to: B, amount: '250', attack: 'stranger' });
  assert.deepEqual([r.decision, r.reason], ['BLOCKED', 'Receiver not eligible']);
  assert.equal(await shares('AEGIS device'), 750);
});

test('a receiver swapped after the approval is refused by the register', async () => {
  const answer = service.request({ to: B, amount: '100', attack: 'after' });
  await sim.press('a');
  const r = await answer;
  assert.equal(r.decision, 'APPROVED');
  const s = await service.submit(r.id);
  assert.equal(s.refusedByRegister, true, s.blocked);
  assert.match(s.blocked, /signature does not match/);
  assert.equal((await service.balances()).find((b) => b.address === D).shares, 0);
});

test('the audit checks every receipt with the register, and the receipts verify on their own', async () => {
  const a = await service.audit();
  assert.deepEqual([a.ok, a.findings], [true, []]);
  assert.deepEqual(a.rows.map((x) => x.decision), ['APPROVED', 'REJECTED', 'REJECTED', 'BLOCKED', 'APPROVED']);
  const receipts = await service.exportReceipts();
  const { key } = await device.hello();
  assert.equal(verifyReceipts(receipts, key).length, 5);
  assert.throws(() => verifyReceipts([{ ...receipts[0], amount: 251 }], key), /signature is wrong/);
});
