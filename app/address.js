// SPDX-License-Identifier: Apache-2.0
// Prints the address of the connected device, needed once to deploy the register:  npm run address
import { Device } from './device.js';

try {
  const { address } = await new Device().hello();
  // Exit only once the address is written: a read of the serial port is still pending.
  process.stdout.write(`${address}\n`, () => process.exit(0));
} catch (err) {
  console.error(err.message);
  process.exit(1);
}
