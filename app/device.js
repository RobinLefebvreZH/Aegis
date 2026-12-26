// SPDX-License-Identifier: Apache-2.0
// Talks to AEGIS over USB: one JSON message per line. No npm dependency: the serial port is opened
// as a file after `stty` has set it to raw mode. One question at a time.

import { execFile } from 'node:child_process';
import { close, constants, existsSync, open, read, readdirSync, write } from 'node:fs';
import { promisify } from 'node:util';

const run = promisify(execFile);
const openFile = promisify(open);
const writeFile = promisify(write);
const PORT = process.platform === 'darwin' ? /^cu\.usbmodem/ : /^ttyACM/;

export function findPort(env = process.env, list = () => readdirSync('/dev')) {
  if (env.AEGIS_DEVICE) return env.AEGIS_DEVICE;
  const ports = list().filter((n) => PORT.test(n)).sort();
  if (!ports.length) throw new Error('No AEGIS found. Connect it by USB and close Thonny, which keeps the port busy.');
  if (ports.length > 1) throw new Error(`Several devices found (${ports.join(', ')}). Set AEGIS_DEVICE in .env, for example /dev/${ports[0]}`);
  return `/dev/${ports[0]}`;
}

export class Device {
  #fd = null; #path; #lines = []; #waiting = null; #queue = Promise.resolve(); #rest = '';

  constructor({ path } = {}) { this.#path = path; }

  async #connect() {
    if (this.#fd !== null) return;
    const path = this.#path ?? findPort();
    const fd = await openFile(path, constants.O_RDWR | constants.O_NOCTTY)
      .catch((err) => { throw new Error(err.code === 'EBUSY' ? 'The port is busy: close Thonny and try again.' : `Cannot open ${path}: ${err.code}`); });
    await run('stty', [process.platform === 'darwin' ? '-f' : '-F', path, 'raw', '-echo', 'min', '0', 'time', '2']);
    this.#fd = fd;
    this.#rest = '';
    this.#lines = [];
    this.#read(fd, path);
  }

  // A read returns after 0.2 s without data (`min 0 time 2`). A read without end would keep the
  // program from stopping on macOS.
  #read(fd, path) {
    const chunk = Buffer.alloc(4096);
    read(fd, chunk, 0, chunk.length, null, (err, n) => {
      if (this.#fd !== fd) return;
      if (err || (!n && !existsSync(path))) {
        this.#fd = null; // unplugged: the next question connects again
        close(fd, () => {});
        this.#waiting?.(null);
        return;
      }
      const parts = (this.#rest + chunk.toString('utf8', 0, n)).split('\n');
      this.#rest = parts.pop().slice(-65536);
      for (const line of parts) {
        let msg;
        try { msg = JSON.parse(line); } catch { continue; } // start-up text of MicroPython
        if (msg && typeof msg === 'object' && typeof msg.t === 'string') this.#lines.push(msg);
      }
      if (this.#lines.length) this.#waiting?.(this.#lines.shift());
      this.#read(fd, path);
    });
  }

  #next(timeoutMs) {
    if (this.#lines.length) return Promise.resolve(this.#lines.shift());
    return new Promise((resolve, reject) => {
      const done = (fn, v) => { clearTimeout(timer); this.#waiting = null; fn(v); };
      const timer = setTimeout(() => done(reject, new Error('AEGIS did not answer. Is main.py running on it, and is it showing "Ready"?')), timeoutMs);
      this.#waiting = (msg) => (msg ? done(resolve, msg) : done(reject, new Error('AEGIS was disconnected.')));
    });
  }

  // Sends one message and returns the answers up to the one `last` accepts.
  ask(message, last, timeoutMs = 12_000) {
    const job = this.#queue.then(async () => {
      await this.#connect();
      this.#lines = [];
      await writeFile(this.#fd, `${JSON.stringify(message)}\n`);
      const answers = [];
      for (;;) {
        const msg = await this.#next(timeoutMs);
        if (msg.t === 'error') throw new Error(`AEGIS: ${msg.error}`);
        answers.push(msg);
        if (last(msg)) return answers;
      }
    });
    this.#queue = job.catch(() => {});
    return job;
  }

  async hello() { return (await this.ask({ t: 'hello' }, (m) => m.t === 'hello')).at(-1); }

  async pair(chain, contract) {
    return (await this.ask({ t: 'pair', chain, contract }, (m) => m.t === 'pair', 90_000)).at(-1);
  }

  async request(req) {
    const { receipt, ms } = (await this.ask({ t: 'request', ...req }, (m) => m.t === 'result' && m.id === req.id, 100_000)).at(-1);
    this.signingMs = ms; // from the decision to the finished receipt, measured by the device, not signed
    return receipt;
  }

  async receipts() {
    const all = await this.ask({ t: 'receipts' }, (m) => m.t === 'end', 30_000);
    const receipts = all.filter((m) => m.t === 'receipt').map((m) => m.receipt);
    if (receipts.length !== all.at(-1).count) throw new Error('The device sent fewer receipts than it counted. Try again.');
    return receipts;
  }
}
