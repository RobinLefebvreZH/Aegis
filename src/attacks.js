// SPDX-License-Identifier: Apache-2.0
// The compromised computer of the demonstration. Each attack changes the request between the form,
// which keeps showing what the user typed, and the device. It touches synthetic test data only.

export const UNKNOWN = '0x000000000000000000000000000000000000bad1';
export const INSIDER = '0x00000000000000000000000000000000000000d1'; // Holder D: eligible, but not who the user chose

export const ATTACKS = Object.freeze({
  none: 'The computer behaves correctly',
  stranger: 'Receiver replaced by an unknown address',
  insider: 'Receiver replaced by another eligible holder',
  amount: 'Amount raised',
  after: 'Receiver replaced after the approval',
});

export function tamper(attack, request) {
  if (!Object.hasOwn(ATTACKS, attack)) throw new Error('Unknown attack');
  if (attack === 'stranger') return { ...request, to: UNKNOWN };
  if (attack === 'insider') return { ...request, to: INSIDER };
  if (attack === 'amount') return { ...request, amount: request.amount < 990 ? 990 : 1000 };
  return { ...request };
}
