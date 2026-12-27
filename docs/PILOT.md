# Pilot plan

The goal is a working proof of concept that shows whether a separate device improves the holder's control over ledger-based securities, while staying within the law at every step. Each phase ends at a gate. No gate is skipped.

## Phase 1: Sepolia pilot with real hardware (synthetic data only)

- Done: wiring, screen, touch and keys tested on the real boards.
- Done: firmware with rules, physical decision, EIP-712 approval and signed receipts; tested with simulated hardware.
- Done: register that moves a holding only with the device's signature; tested on a local chain.
- Done: interface with a simulated attack on the computer; end-to-end test of all parts.
- Done: the firmware on a real Pico 2, with an honest transfer and the attacks ([README](../README.md#results-of-the-pilot)).
- Done: `AegisRegister` on Sepolia, one honest transfer executed, one transfer changed after the approval refused.
- Done: source code of `AegisRegister` verified on Etherscan.
- Done: time to sign measured by the device: 1.5 s for an approval, 0.6 s for a blocked request.
- Done: photographs of the setup and of the attacks, and the 23 receipts ([docs/pilot](pilot)).
- Done: working paper ([docs/paper](paper)).
- To do: case for the current device ([hardware/README.md](../hardware/README.md)).

**Gate 1:** all tests green in CI, the run on real hardware and Sepolia recorded with transaction hashes, then the working paper, with the wiring map and the photographs.

## Phase 2: protecting the key

- Secure element for the key, and no way to read or replace the firmware over USB.
- Firmware in C or Rust with signed boot.
- PIN, lid switch.
- Rules signed by the issuer, with a version and an approval on the device; approval by two persons for large transfers.

**Gate 2:** no known way to obtain the key or an approval without the holder, except by attacks on the chips themselves.

## Phase 3: hardening

- Connection to an ERC-3643 token instead of the minimal register.
- External security audit of firmware, contract and hardware.
- Written legal opinion from a Swiss law firm on the questions in [OPEN_QUESTIONS.md](OPEN_QUESTIONS.md).

**Gate 3:** audit findings closed, legal opinion positive or its conditions implemented. No real securities before this gate.
