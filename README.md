# AEGIS

**A physical approval terminal for tokenised-asset transfers.**

> **Research prototype.** Synthetic data, throwaway test keys and test networks only. AEGIS has had no independent security review and makes no claim of production security or regulatory compliance.

AEGIS moves the final decision on a transfer to a separate device. It shows the transfer, checks it against programmable rules, asks for a physical decision and writes a signed receipt that anyone can check later.

![Demo screens, rendered from the firmware in simulation](docs/screens.png)

*Screens rendered from the firmware in simulation.*

## Status

| Part | State |
|---|---|
| Wiring, screen, touch and buttons | Working on real hardware (Pico 2, 2.8" ILI9341) |
| Rule checks, hold to approve, expiry, replay protection | Written, tested in simulation |
| Signed, chained receipts and offline checker | Written, tested in simulation |
| Portable case | **Being corrected. Do not print yet** |
| ESP32 wireless link | Not started |
| Secure element | Not included. The key is unprotected |
| ERC-3643 and Sepolia | Planned |

## How it works

1. A transfer request arrives. In this version, requests are built-in samples.
2. The policy engine checks request reuse, asset, amount, holder eligibility and country.
3. A transfer that breaks a rule is blocked, with the reason shown.
4. Otherwise the user holds **approve** for 1.5 seconds or presses **reject**. After 60 seconds the request expires.
5. Every outcome is written as a receipt, signed with ECDSA on secp256k1 over SHA-256 and linked to the previous receipt by its hash.

## Run it

Hardware: Raspberry Pi Pico 2, 2.8" 240x320 SPI touch screen (ILI9341/XPT2046), two push buttons. See [docs/wiring.md](docs/wiring.md).

1. Install [MicroPython for the Pico 2](https://micropython.org/download/RPI_PICO2/).
2. Run `firmware/aegis_test.py` in [Thonny](https://thonny.org) to check the wiring.
3. Run `firmware/aegis_demo.py`.

Check the receipts on a computer with Python 3.8 or later:

```
python tools/aegis_verify.py aegis_receipts.jsonl --key FIRST16...LAST16
```

The two halves of the key are on the AEGIS home screen. Change any value in the file and the check fails.

## Tests

No hardware or extra packages needed:

```
python -m unittest discover tests
```

## Repository

| Folder | Contents |
|---|---|
| `firmware/` | Pico 2 wiring test and demo |
| `tools/` | Receipt checker |
| `tests/` | Automated tests with simulated hardware |
| `hardware/portable/` | Current case, STL and CAD files |
| `hardware/desktop/` | Earlier desktop case for an Arduino UNO Q |
| `docs/` | Wiring and threat model |

## Security

Read the [threat model](docs/threat-model.md) first. The short version: the receipts show whether a record was changed, but the device does not protect its key.

## Author

Robin Lefebvre, [github.com/RobinLefebvreZH](https://github.com/RobinLefebvreZH)
