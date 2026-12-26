// Calls to Sepolia through Foundry's `cast`. No signing code lives here: `cast` signs with the
// encrypted Foundry keystores. Each keystore password is passed as a file path (owner-only file in
// a private temporary folder, deleted when the interface stops), never as an argument, because
// process arguments are visible to other users of the machine. Commands run without a shell.

import { execFile } from 'node:child_process';
import { promisify } from 'node:util';

const exec = promisify(execFile);
const ADDRESS = /^0x[0-9a-fA-F]{40}$/;

function jsonError(stdout) {
  try {
    const { errors } = JSON.parse(stdout);
    return errors?.[0]?.message ? `Error: ${errors[0].message}` : undefined;
  } catch { return undefined; }
}

// The most useful line of cast's error output: Foundry may print warnings (for example about
// .env) after the actual error, so lines starting with "Warning" are skipped. If stderr holds no
// error, stdout is searched too (newer versions of cast answer --json there, errors included), and failing that the exit code, signal or timeout is reported,
// so that the interface never shows a bare "cast failed". The RPC URL, which contains an API key,
// is removed from everything returned.
export function castError(stderr, rpcUrl, { stdout = '', code, signal, killed, timeoutMs } = {}) {
  const lines = (text) => String(text || '').split('\n').map((l) => l.trim()).filter(Boolean);
  const err = lines(stderr);
  const out = lines(stdout);
  let pick = err.find((l) => /^error/i.test(l)) ?? out.find((l) => /^error/i.test(l)) ?? jsonError(stdout)
    ?? err.filter((l) => !/^warning/i.test(l)).pop();
  if (!pick) {
    if (killed || signal) pick = timeoutMs ? `cast did not finish within ${timeoutMs / 1000} s and was stopped` : `cast was stopped (${signal ?? 'killed'})`;
    else if (code !== undefined && code !== null) pick = `cast exited with code ${code} without an error message`;
    else pick = 'cast failed without an error message';
  }
  return rpcUrl ? pick.split(rpcUrl).join('[rpc]') : pick;
}

// Minimum priority fee (tip) in wei on every transaction, so that none sits unmined when the base
// fee rises. The node still estimates the rest of the fee. Override with TX_PRIORITY_FEE_WEI.
export function priorityFee(env = process.env) {
  const v = env.TX_PRIORITY_FEE_WEI;
  return /^[0-9]+$/.test(v ?? '') ? v : '10000';
}

export class Cast {
  #rpcUrl; #passwordFiles; #cast; #keystoreDir;

  // keystoreDir: only for tests, which keep their keystore outside Foundry's own folder.
  constructor({ rpcUrl, passwordFiles = {}, cast = 'cast', keystoreDir = null }) {
    if (!rpcUrl) throw new Error('SEPOLIA_RPC_URL is required');
    this.#rpcUrl = rpcUrl;
    this.#passwordFiles = passwordFiles;
    this.#cast = cast;
    this.#keystoreDir = keystoreDir;
  }

  // Errors from execFile repeat the whole command line, which contains the RPC URL and its key.
  async #run(args, timeout) {
    try {
      return (await exec(this.#cast, args, { timeout, maxBuffer: 4 * 1024 * 1024 })).stdout;
    } catch (err) {
      throw new Error(castError(err.stderr, this.#rpcUrl, { stdout: err.stdout, code: err.code, signal: err.signal, killed: err.killed, timeoutMs: timeout }));
    }
  }

  #keystore(account) {
    const file = this.#passwordFiles[account];
    if (!file) throw new Error(`No keystore password for ${account}`);
    return [...(this.#keystoreDir ? ['--keystore', `${this.#keystoreDir}/${account}`] : ['--account', account]), '--password-file', file];
  }

  async address(account) {
    return (await this.#run(['wallet', 'address', ...this.#keystore(account)], 60_000)).trim();
  }

  async call(to, signature, args = []) {
    if (!ADDRESS.test(to)) throw new Error('Invalid contract address');
    return (await this.#run(['call', to, signature, ...args.map(String), '--rpc-url', this.#rpcUrl], 60_000)).trim();
  }

  // Sends one transaction and waits for its receipt. Returns the transaction hash.
  async send(account, to, signature, args = []) {
    if (!ADDRESS.test(to)) throw new Error('Invalid contract address');
    const out = await this.#run(['send', to, signature, ...args.map(String), '--rpc-url', this.#rpcUrl, ...this.#keystore(account), '--priority-gas-price', priorityFee(), '--json'], 180_000);
    const receipt = JSON.parse(out);
    if (receipt.status !== '0x1') throw new Error(`Transaction failed: ${receipt.transactionHash}`);
    return receipt.transactionHash;
  }

  // True if the transaction exists and succeeded.
  async txSucceeded(hash) {
    if (!/^0x[0-9a-fA-F]{64}$/.test(hash)) return false;
    try {
      return JSON.parse(await this.#run(['receipt', hash, '--json', '--rpc-url', this.#rpcUrl], 60_000)).status === '0x1';
    } catch {
      return false;
    }
  }
}

// `cast call` prints numbers as "123 [1.23e2]"; keep the exact integer.
export function firstInt(output) {
  const m = String(output).match(/^\s*(\d+)/);
  if (!m) throw new Error('Unexpected output from cast');
  return BigInt(m[1]);
}
