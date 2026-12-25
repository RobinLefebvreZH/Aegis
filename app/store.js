// SPDX-License-Identifier: Apache-2.0
// The interface's own record of transfers: what the user asked for, the device's receipt and the
// transaction. Kept outside the repository. No key is stored here.

import { existsSync, mkdirSync, readFileSync, renameSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

export const defaultStateDir = (env = process.env) => env.STATE_DIR || join(homedir(), '.local', 'share', 'aegis');

export class Store {
  #file; #data;

  constructor(dir) {
    mkdirSync(dir, { recursive: true, mode: 0o700 });
    this.#file = join(dir, 'transfers.json');
    this.#data = existsSync(this.#file) ? JSON.parse(readFileSync(this.#file, 'utf8')) : { device: null, transfers: [] };
  }

  get device() { return this.#data.device; }
  set device(d) { this.#data.device = d; this.#save(); }
  get transfers() { return this.#data.transfers; }
  transfer(id) { return this.#data.transfers.find((t) => t.id === id); }

  put(t) {
    const i = this.#data.transfers.findIndex((x) => x.id === t.id);
    if (i < 0) this.#data.transfers.push(t); else this.#data.transfers[i] = t;
    this.#save();
  }

  #save() {
    writeFileSync(`${this.#file}.tmp`, `${JSON.stringify(this.#data, null, 2)}\n`, { mode: 0o600 });
    renameSync(`${this.#file}.tmp`, this.#file);
  }
}
