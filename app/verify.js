// SPDX-License-Identifier: Apache-2.0
// Checks a file of receipts copied from the device, without the device or the interface:
//   npm run verify -- aegis_receipts_v2.jsonl <public key of the device>
import { readFileSync } from 'node:fs';
import { verifyReceipts } from '../src/receipts.js';

const [file, key] = process.argv.slice(2);
if (!file) {
  console.error('Usage: npm run verify -- <file> [public key of the device]');
  process.exit(2);
}
try {
  const receipts = readFileSync(file, 'utf8').split('\n').filter((l) => l.trim()).map((l) => JSON.parse(l));
  verifyReceipts(receipts, key);
  for (const r of receipts) console.log(`${String(r.seq).padStart(4)}  ${r.decision.padEnd(9)} ${String(r.amount).padStart(9)} to ${r.to}  ${r.reason}`);
  console.log(`\nOK: ${receipts.length} receipts, unchanged and in order.`);
  console.log(`Compare the number with the device: receipts missing at the end cannot be detected here.`);
  if (!key) console.log(`The key was NOT checked. Compare it with the device: ${receipts[0].key}`);
} catch (err) {
  console.error(`FAILED: ${err.message}`);
  process.exit(1);
}
