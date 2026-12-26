// SPDX-License-Identifier: Apache-2.0
// The workflow, independent of the web layer. The computer prepares and submits; the device decides.
//
// 1. pair: the device is bound to one register, confirmed on the device.
// 2. request: the transfer goes to the device, which shows it and answers with a signed receipt.
//    In the demonstration, a simulated attack changes it on the way.
// 3. submit: an approved transfer goes to AegisRegister, which checks the device's signature itself.
// 4. audit: every receipt of the device is checked and compared with the register.

import { randomBytes } from 'node:crypto';
import { ATTACKS, INSIDER, tamper } from '../src/attacks.js';
import { signatureValid, verifyReceipts } from '../src/receipts.js';
import { firstInt } from './cast.js';

export const LOCAL = Object.freeze({ chainId: 31337, contract: '0x000000000000000000000000000000000000ae91' });
const SUBMIT = 'transferApproved(address,address,uint256,uint256,uint256,bytes32,uint8,bytes32,bytes32)';
const VALID_FOR_S = 30 * 60;

export class AegisService {
  #device; #store; #chain; #holders; #now; #info = null;

  // chain: null, or { cast, account, contract, chainId }. holders: from firmware/aegis_rules.json.
  constructor({ device, store, holders, chain = null, now = () => Date.now() }) {
    this.#device = device;
    this.#store = store;
    this.#chain = chain;
    this.#now = now;
    this.#holders = Object.entries(holders).map(([address, h]) => ({ address: address.toLowerCase(), ...h }));
  }

  #name(address) { return this.#holders.find((h) => h.address === address)?.name ?? 'Unknown address'; }
  #target() { return this.#chain ? { chainId: this.#chain.chainId, contract: this.#chain.contract.toLowerCase() } : LOCAL; }

  #paired() {
    const t = this.#target();
    return this.#info?.pair?.chain === t.chainId && this.#info?.pair?.contract === t.contract;
  }

  // The device's key is remembered at the first connection. Another key later is reported, because
  // it means another device, or one whose state was reset.
  async connect() {
    const info = await this.#device.hello();
    if (info.app !== 'aegis' || info.version !== 2) throw new Error('This is not an AEGIS device with this version of the firmware.');
    this.#info = info;
    const known = this.#store.device;
    if (!known) this.#store.device = { key: info.key, address: info.address };
    return { ...this.status(), changed: Boolean(known && known.key !== info.key) };
  }

  // Accepts the connected device as the known one, after the user compared its address.
  async trust() {
    const info = await this.#device.hello();
    this.#info = info;
    this.#store.device = { key: info.key, address: info.address };
    return this.status();
  }

  async pair() {
    const t = this.#target();
    const r = await this.#device.pair(t.chainId, t.contract);
    if (!r.ok) return { blocked: r.reason === 'EXPIRED' ? 'No decision on the device.' : 'Refused on the device.' };
    await this.connect();
    return this.status();
  }

  status() {
    return {
      device: this.#info && { address: this.#info.address, key: this.#info.key, receipts: this.#info.receipts, asset: this.#info.asset, rules: this.#info.rules, paired: this.#paired(), known: this.#store.device?.key === this.#info.key },
      register: this.#chain ? { contract: this.#chain.contract, chainId: this.#chain.chainId } : null,
      holders: this.#holders,
      attacks: ATTACKS,
      transfers: this.#store.transfers.map((t) => ({
        id: t.id, createdAt: t.createdAt, attack: t.attack, intended: { ...t.intended, name: this.#name(t.intended.to) },
        signed: { to: t.receipt.to, amount: t.receipt.amount, name: this.#name(t.receipt.to) },
        decision: t.receipt.decision, reason: t.receipt.reason, seq: t.receipt.seq, differs: t.differs, tx: t.tx ?? null, error: t.error ?? null,
      })).reverse(),
    };
  }

  async balances() {
    if (!this.#chain || !this.#info) return [];
    const of = async (a) => Number(firstInt(await this.#chain.cast.call(this.#chain.contract, 'balanceOf(address)(uint256)', [a])));
    const rows = [{ name: 'AEGIS device', address: this.#info.address.toLowerCase() }, ...this.#holders];
    return Promise.all(rows.map(async (r) => ({ name: r.name, address: r.address, shares: await of(r.address) })));
  }

  async #nonce(from) {
    if (this.#chain) return Number(firstInt(await this.#chain.cast.call(this.#chain.contract, 'nonces(address)(uint256)', [from])));
    return this.#store.transfers.filter((t) => t.receipt.decision === 'APPROVED').length;
  }

  async request({ to, amount, attack = 'none' }) {
    const receiver = String(to ?? '').toLowerCase();
    if (!/^0x[0-9a-f]{40}$/.test(receiver)) throw new Error('Receiver: a complete address');
    if (!/^[1-9][0-9]{0,8}$/.test(String(amount ?? ''))) throw new Error('Shares: a whole number above zero');
    if (!Object.hasOwn(ATTACKS, attack)) throw new Error('Unknown attack');
    await this.connect();
    if (this.#info.key !== this.#store.device.key) throw new Error('Another device is connected. Compare its address and accept it first.');
    if (!this.#paired()) throw new Error('Pair the device with the register first.');

    const intended = { to: receiver, amount: Number(amount) };
    const id = `R-${randomBytes(6).toString('hex')}`;
    const base = { id, ...intended, nonce: await this.#nonce(this.#info.address), deadline: Math.floor(this.#now() / 1000) + VALID_FOR_S };
    const receipt = await this.#device.request(tamper(attack, base));
    if (receipt.id !== id || receipt.key !== this.#info.key || !signatureValid(receipt)) throw new Error('The answer is not signed by the device.');

    const differs = [];
    if (receipt.to !== intended.to) differs.push(`receiver: you chose ${this.#name(intended.to)}, the device was asked for ${this.#name(receipt.to)}`);
    if (receipt.amount !== intended.amount) differs.push(`shares: you typed ${intended.amount}, the device was asked for ${receipt.amount}`);
    this.#store.put({ id, createdAt: new Date(this.#now()).toISOString(), attack, intended, receipt, differs });
    return { id, decision: receipt.decision, reason: receipt.reason, seq: receipt.seq, ms: this.#device.signingMs, differs, signed: { to: receipt.to, amount: receipt.amount, name: this.#name(receipt.to) } };
  }

  // Submits an approved transfer. The attack "after" swaps the receiver here, once the signature
  // exists: the register then recovers another signer and refuses.
  async submit(id) {
    const t = this.#store.transfer(id);
    if (!t) throw new Error('Unknown transfer');
    if (!this.#chain) return { blocked: 'Sepolia is off: set it up to submit transfers (README).' };
    if (t.receipt.decision !== 'APPROVED') return { blocked: 'Not approved on the device: there is no signature to submit.' };
    if (t.tx) return { blocked: 'Already submitted.' };
    const r = t.receipt;
    const to = t.attack === 'after' ? INSIDER : r.to;
    const sig = r.approval;
    const args = [r.from, to, r.amount, r.nonce, r.deadline, `0x${r.rules}`, parseInt(sig.slice(128), 16), `0x${sig.slice(0, 64)}`, `0x${sig.slice(64, 128)}`];
    try {
      t.tx = await this.#chain.cast.send(this.#chain.account, this.#chain.contract, SUBMIT, args);
      t.error = null;
    } catch (err) {
      t.error = refusal(err.message);
      this.#store.put(t);
      return { blocked: t.error, refusedByRegister: t.error.startsWith('Refused by the register') };
    }
    this.#store.put(t);
    return { tx: t.tx };
  }

  // The auditor: all receipts from the device, checked without trusting this computer's records.
  async audit() {
    await this.connect();
    const receipts = await this.#device.receipts();
    if (!receipts.length) return { ok: null, findings: ['No receipts yet.'], rows: [] };
    try {
      verifyReceipts(receipts, this.#store.device.key);
    } catch (err) {
      return { ok: false, findings: [err.message], rows: [] };
    }
    const findings = [];
    const rows = [];
    for (const r of receipts) {
      const t = this.#store.transfer(r.id);
      let register = null;
      if (t?.tx && this.#chain && r.contract === this.#chain.contract.toLowerCase()) register = await this.#chain.cast.txSucceeded(t.tx);
      if (register === false) findings.push(`Receipt ${r.seq}: its transaction is not confirmed on the register`);
      rows.push({ seq: r.seq, id: r.id, to: this.#name(r.to), amount: r.amount, decision: r.decision, reason: r.reason, register });
    }
    if (this.#chain) {
      const executed = await this.#nonce(this.#info.address);
      const here = receipts.filter((r) => r.contract === this.#chain.contract.toLowerCase() && r.chain === this.#chain.chainId && r.decision === 'APPROVED');
      const approved = new Set(here.map((r) => r.nonce)).size;
      if (executed > approved) findings.push(`The register executed ${executed} transfers, but the device holds approvals for ${approved}`);
    }
    return { ok: findings.length === 0, findings, rows };
  }

  async exportReceipts() { return this.#device.receipts(); }
}

// Errors of AegisRegister, by the first four bytes of the hash of their signature.
const ERRORS = [
  ['InvalidApproval', '0x1f3e0de8', 'the signature does not match this transfer'],
  ['Expired', '0x203d82d8', 'the approval has expired'],
  ['WrongNonce', '0xd9c6386f', 'this transfer number was already used'],
  ['InsufficientBalance', '0xf4d678b8', 'not enough shares'],
  ['NotEligible', '0x3a1c1545', 'the receiver is not eligible'],
];

export function refusal(message) {
  const found = ERRORS.find(([name, selector]) => message.includes(`${name}(`) || message.includes(selector));
  return found ? `Refused by the register: ${found[2]}.` : message;
}
