# Threat model

Version 1, for the Pico 2 demo. Written by the project itself and not independently reviewed.

## What AEGIS tries to protect

- **The decision:** no approval without a deliberate physical action on the device.
- **What the user sees:** the transfer shown is the transfer signed.
- **The record:** later changes to a receipt can be detected.

## Trust

The Pico 2, its firmware, its screen and its buttons are trusted. Any computer, network or radio connected to it is not. The ESP32 is meant to pass messages on and never to hold a key.

## Threats

| Threat | Current measure | What remains |
|---|---|---|
| Accidental approval | Hold for 1.5 s. Keys held from before are ignored. Reject wins | A user can still approve without reading |
| Transfer that breaks the rules | Checked on the device before approval | The rules are editable by anyone with USB access |
| Same request sent twice | Used request numbers are kept in the receipt log | Deleting the log and the key resets this |
| Old request approved late | Expires after 60 s | Timed from display. The device has no trusted clock |
| Receipt edited, removed from the middle or reordered | Signature and hash chain | None known, while the key is secret |
| Last receipts deleted | Count shown on the device | The checker cannot detect it alone |
| Forged log with another key | Checker compares the key with the one on the device | Only if `--key` is used |
| Key copied over USB | **None** | Anyone with USB access can read the key file |
| Firmware replaced | **None** | No signed boot or attestation |
| Case opened | **None** | No tamper detection |
| Timing or power analysis | **None** | The signing code is not constant-time |
| Weak random numbers | Signing nonces follow RFC 6979 | The key itself relies on MicroPython's `os.urandom` |

## Before any use beyond the laboratory

A secure element, signed firmware, USB lockdown, tamper detection, constant-time cryptography and an independent security review.
