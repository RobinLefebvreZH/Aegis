// SPDX-License-Identifier: Apache-2.0
// Prints the address of the connected device, needed once to deploy the register:  npm run address
import { Device } from './device.js';

try {
  console.log((await new Device().hello()).address);
  process.exit(0);
} catch (err) {
  console.error(err.message);
  process.exit(1);
}
