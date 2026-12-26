// Starts the local interface:  npm run ui
//
// Without Sepolia settings in .env, requests, approvals and receipts work with the device alone.
// With SEPOLIA_RPC_URL, ISSUER_ACCOUNT and AegisRegister deployed (README), it asks once for the
// keystore password, without echoing it, and submits approved transfers to Sepolia.
// Serves the interface on http://127.0.0.1:<UI_PORT>.

import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { Cast } from './cast.js';
import { Device } from './device.js';
import { Store, defaultStateDir } from './store.js';
import { AegisService } from './service.js';
import { createApp } from './server.js';
import { loadDeployment } from './deployment.js';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');

function askHidden(question) {
  return new Promise((resolve, reject) => {
    const { stdin, stdout } = process;
    if (!stdin.isTTY) return reject(new Error('Run this in a terminal: passwords are typed, never passed as arguments.'));
    stdin.setRawMode(true);
    stdout.write(question);
    stdin.resume();
    let value = '';
    const onData = (buf) => {
      for (const ch of buf.toString('utf8')) {
        if (ch === '\r' || ch === '\n') {
          stdin.setRawMode(false); stdin.pause(); stdin.off('data', onData); stdout.write('\n');
          return resolve(value);
        }
        if (ch === '\u0003') { stdout.write('\n'); process.exit(130); }
        if (ch === '\u007f') value = value.slice(0, -1);
        else value += ch;
      }
    };
    stdin.on('data', onData);
  });
}

let chain = null;
const env = process.env;
const d = loadDeployment();
if (env.SEPOLIA_RPC_URL && env.ISSUER_ACCOUNT && d?.contracts?.aegisRegister) {
  const account = env.ISSUER_ACCOUNT;
  const secretDir = mkdtempSync(join(tmpdir(), 'aegis-'));
  process.on('exit', () => rmSync(secretDir, { recursive: true, force: true }));
  const file = join(secretDir, 'password');
  writeFileSync(file, await askHidden(`Keystore password for ${account}: `), { mode: 0o600 });
  const cast = new Cast({ rpcUrl: env.SEPOLIA_RPC_URL, passwordFiles: { [account]: file } });
  await cast.address(account).catch(() => { throw new Error(`Wrong password for ${account}, or no such keystore (cast wallet list).`); });
  chain = { cast, account, contract: d.contracts.aegisRegister, chainId: d.chainId };
} else {
  console.log('Sepolia is off (see README): requests, approvals and receipts work with the device alone.');
}
for (const sig of ['SIGINT', 'SIGTERM', 'SIGHUP']) process.on(sig, () => process.exit(0));

const { holders } = JSON.parse(readFileSync(join(ROOT, 'firmware', 'aegis_rules.json'), 'utf8'));
const service = new AegisService({ device: new Device(), store: new Store(defaultStateDir()), holders, chain });
const app = createApp({ service });
const port = await app.listen(Number(env.UI_PORT || 8793)).catch((err) => {
  if (err.code === 'EADDRINUSE') console.error(`Port ${err.port} is in use: AEGIS already runs in another window. Stop it there with Ctrl+C.`);
  else console.error(err.message);
  process.exit(1);
});
console.log(`\nAEGIS pilot running on http://127.0.0.1:${port}   (simple view: http://127.0.0.1:${port}/easy)`);
console.log(chain ? `Register on Sepolia: ${chain.contract}` : 'No transactions.');
console.log('Synthetic data only. Press Ctrl+C to stop.\n');
