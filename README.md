# AEGIS

Physical approval of transfers of ledger-based securities, on a device the computer cannot control (Art. 973d ff. CO).

> **Status:** research prototype. Not audited. Synthetic data and test networks only. Nothing in this repository is legal, tax or investment advice.

![The computer says Holder B, the device shows Holder D](docs/pilot/receiver_changed.jpg)

*A hacked computer claims the shares go to Holder B. The device shows whom it was really asked to sign for.*

## Why this exists

A transfer of tokenised shares is usually approved on the same computer that prepared it. If that computer is compromised, it can show one transfer and have another one signed, and the holder cannot notice. Swiss law asks more of a register of ledger-based securities: it must give the holders, not the issuer, the power to dispose of their rights by technical means, and protect the register against unauthorised changes (Art. 973d para. 2 CO).

AEGIS is a small separate device with its own screen and two keys. The shares sit on the address of the device. A computer can only ask for a transfer. AEGIS checks it against its own rules, shows what it is about to sign, and signs only after the approve key was held. The register on Ethereum Sepolia accepts nothing else, and the issuer has no function to move a holding.

## Goal

A working proof of concept on Ethereum Sepolia with real hardware, then hardening of the device. See [docs/PILOT.md](docs/PILOT.md). The working paper *The Holder's Own Screen* is in [docs/paper](docs/paper/AEGIS_Paper.pdf).

## What is in this repository

- `firmware/main.py`: the device. Checks a request, shows it, waits for a physical decision, signs, and writes a receipt for every outcome.
- `firmware/crypto.py`: Keccak-256, ECDSA on secp256k1 and the EIP-712 digest, because MicroPython provides none of them.
- `firmware/aegis_rules.json`: the rules of the device: eligible holders, allowed countries, limit. All synthetic.
- `firmware/simulator.py`: the same firmware on a computer, for a first look without hardware.
- `contracts/AegisRegister.sol`: a minimal register. A holding moves only with the signature of the device that holds it.
- `app/`: a local interface (Node.js, no framework, no npm dependency), with a simulated attack on the computer.
- `src/receipts.js`: checks the signed receipts without the device.
- `test/`: tests of the firmware, the contract, the receipts and the interface, and an end-to-end test of all of them together.
- `hardware/`: print files of an earlier case. **None fits the current device yet**, see [hardware/README.md](hardware/README.md).

## The attack you can try

| The computer | What stops it |
|---|---|
| replaces the receiver by an unknown address | the rules on the device block it, nobody can approve it |
| replaces the receiver by another eligible holder | the screen of the device shows the real receiver; the person rejects |
| raises the amount | the screen of the device shows the real amount; the person rejects |
| waits for the approval, then replaces the receiver | the register recovers another signer and refuses |

The second and third depend on a person who reads the screen. AEGIS makes the truth visible; it cannot make anyone read it.

## What is deliberately not here (yet)

- A secure element, signed firmware and tamper detection. The key lies unprotected in the memory of the Pico (see Known limitations).
- ERC-3643. The register is a minimal contract, to keep the question small; connecting to a T-REX token is a later step.
- Approval by two persons.
- Wireless communication. The device needs none, and each radio adds a way in.
- The registration agreement (Art. 973d para. 2 no. 3 CO). The transfer records the hash of the rules the device applied, not the agreement itself.

## Layout

```
firmware/             MicroPython code of the device, rules, wiring test, simulator
contracts/            AegisRegister.sol (own code, Apache-2.0)
script/Deploy.s.sol   Sepolia deployment (Foundry)
src/                  receipt checks and simulated attacks
app/                  local interface and USB link
test/                 js, foundry, firmware and e2e tests
deployments/          address of the Sepolia deployment, written on first start
hardware/             print files of an earlier case
docs/                 architecture, legal basis, sources, threat model, open questions, pilot plan
```

## Quick start without hardware

Requires **Node.js 22 or later** and Python 3, on macOS or Linux. No npm dependency.

```bash
git clone https://github.com/RobinLefebvreZH/Aegis.git
cd Aegis
npm test
npm run test:firmware
npm run simulator
```

The simulator prints a path such as `/dev/ttys004`. In a second terminal, in the same folder, with that path:

```bash
AEGIS_DEVICE=/dev/ttys004 npm run ui
```

Open `http://127.0.0.1:8793/easy`. In the simulator, `a` and Enter holds approve, `r` and Enter presses reject.

## With the device

Raspberry Pi Pico 2, 2.8 inch SPI screen (ILI9341) and two push buttons, wired as in [docs/DEVICE_WIRING.md](docs/DEVICE_WIRING.md).

1. Install [MicroPython for the Pico 2](https://micropython.org/download/RPI_PICO2/).
2. Check the wiring with `firmware/wiring_test.py` in [Thonny](https://thonny.org/).
3. Save `main.py`, `crypto.py`, `display.py` and `aegis_rules.json` from `firmware/` on the Pico, under the same names.
4. Close Thonny, which keeps the port busy, and reconnect the Pico. Its screen says "Ready" and shows its address.
5. `npm run ui`, then open `http://127.0.0.1:8793/easy`.

**Detailed view**, at `http://127.0.0.1:8793`:

1. **connect** and compare the address with the screen of the device, then **pair** it with the register, which is confirmed on the device;
2. choose a receiver, a number of shares and how the computer behaves, and **send to the device**;
3. decide on the device. The interface then compares what you asked for with what the device was asked to sign;
4. **submit** an approved transfer (with Sepolia);
5. **audit all receipts**: signatures, order, and execution on the register.

To check a saved file of receipts without the device: `npm run verify -- aegis_receipts_v2.jsonl <public key>`.

### Results of the pilot

Run on 26 December 2026 with a real Pico 2, screen and keys, and with [AegisRegister on Sepolia](https://sepolia.etherscan.io/address/0x3B30B9608Ee39299F448EBfbbE948361b8712c07). All 23 requests of the day, nothing left out; the first eight were made before the register was deployed.

| The computer | Requests | Decision on the device | Outcome |
|---|---|---|---|
| honest | 10 | 4 approved, 5 rejected, 1 expired | 3 executed on Sepolia, 1 approved before the deployment |
| other receiver | 3 | **1 approved**, 2 rejected | 1 changed transfer signed, before the deployment |
| 990 instead of 250 | 3 | **1 approved**, 2 rejected | 1 changed transfer signed, before the deployment |
| unknown receiver | 3 | 3 blocked by the rules | nobody could approve them |
| receiver swapped after the approval | 4 | 3 approved, 1 rejected | 3 submitted, none executed |

The two approved attacks show the main limit: the device displayed the changed transfer, and it was approved all the same. Executed transfers: [first](https://sepolia.etherscan.io/tx/0x22c1f6bd9da4c976a66c9f7c2113478aafa1cb98bc578e5e02bcaf14184e2cea), [second](https://sepolia.etherscan.io/tx/0xd36d682448ecf77fc198b9896d03955a047997689c49e1d2b8a72020885c09ad), [third](https://sepolia.etherscan.io/tx/0xff8730996168226ab5f42b9c3a2da668005a96641858a4d6a0acab24786547c9). A refusal comes when the node simulates the transaction before sending it, so there is no failed transaction to look up. From decision to finished receipt, the device needed 1.5 s for an approval and 0.6 s for a blocked request.

Check all 23 receipts yourself, without the device:

```bash
npm run verify -- docs/pilot/receipts.jsonl 026c77101698f3ab8548cc0e4ccd140ba6ca50f7c636793780b50b1534391c70de
```

### Sepolia

Needs [Foundry](https://getfoundry.sh/) and one keystore with a little Sepolia ETH, which becomes the issuer. The pilot reuses that of the other projects.

```bash
git submodule update --init --depth 1
cp .env.example .env
npm run address
```

Fill in `SEPOLIA_RPC_URL` in `.env`, then deploy with the address of the device:

```bash
DEVICE_ADDRESS=0x... forge script script/Deploy.s.sol --rpc-url sepolia --account pilot-admin --broadcast --slow --skip-simulation --priority-gas-price 10000
npm run ui
```

Deploy only once: if `deployments/sepolia.json` exists, the register is deployed and the interface uses it. The script admits the device and two synthetic holders and issues 1,000 shares to the device. The device then has to be paired with this register.

## Design decisions

- **The device is the holder.** The shares sit on the address of the device, so its signature is the holder's own act of disposal. The issuer admits holders and issues shares, but cannot move them (Art. 973d para. 2 no. 1 CO).
- **The device trusts nothing it receives.** Names come from its own rules, never from the computer. An unknown address is shown as unknown and blocked.
- **The signature covers everything shown.** Receiver, amount, transfer number, deadline, register, network and the hash of the rules are signed together (EIP-712). Changing one makes the signature useless.
- **Pairing is a physical act.** The device signs for one register only, whose address the holder confirms on the device. Otherwise a compromised computer could name a register of its own.
- **Restrictions are checked twice.** On the device, before anyone can approve; and in the register, which the issuer controls. The device protects the holder, the register protects the issuer.
- **Refusals leave a trace.** Rejected, blocked and expired requests are signed and chained like approvals.
- **Holding, not tapping.** Approve must be held for 1.5 seconds, reject acts at once, and a key held from before does not count.
- **Own cryptography only where unavoidable.** MicroPython has neither Keccak nor secp256k1. The code is small and checked against published vectors, against the contract and against OpenSSL in Node.js, but it is not constant-time and not audited.

## Configuration

Copy `.env.example` to `.env` only for Sepolia. `.env` is ignored by git and must never contain a private key or any other secret value; the issuer's key stays in Foundry's encrypted keystore and its password is typed at startup. See [SECURITY.md](SECURITY.md).

## Known limitations

- **The key is not protected.** Anyone with USB access to the Pico can read it or replace the firmware. The Pico 2 offers signed boot and protected storage, but MicroPython as used here does not make use of them. Test keys only.
- **A new device means new shares.** If the device is lost or broken, nobody can move the shares. Art. 973h CO provides for cancellation by a court; the pilot has no procedure for it.
- **No trusted clock.** The device shows the deadline but cannot check it; the register does.
- **Missing receipts at the end cannot be detected from a file alone.** Compare the number with the device.
- **The balance is not shown.** The device cannot verify what the computer says about the register, so it shows nothing about it.
- **Public metadata.** Holdings and transfers on Sepolia are public.
- **One device, one day, one person.** The runs above show that the parts work together, not how reliable they are or how people behave.

## Legal basis

Every provision below is reproduced **in full, in French and German**, with links to the official source, in [docs/LEGAL_BASIS.md](docs/LEGAL_BASIS.md).

| Provision | Why it matters here |
|---|---|
| Art. 973d CO | The register gives the power of disposal to the holders, not to the issuer, and is protected against unauthorised changes. |
| Art. 973f CO | The transfer follows the rules of the registration agreement. |
| Art. 973e CO | Whoever acquires in good faith from the registered holder is protected, even if the seller could not dispose: a wrongly signed transfer may be final. |
| Art. 973h CO | Cancellation by a court when the holder has lost the power of disposal, for example the device. |
| Art. 973i CO | The issuer informs each acquirer how the register works and how it is protected, and is liable for it. |
| Art. 685a and 685b CO | The articles may make transfers of registered shares subject to the company's consent, which it may refuse only on certain grounds. |
| Art. 686 CO | The share register, which remains decisive towards the company. |
| Art. 14 CO | Only a qualified electronic signature equals a handwritten one. The signature of AEGIS is not one. |

## Documentation

- [Working paper](docs/paper/AEGIS_Paper.pdf): the legal and technical analysis, with the pilot
- [Architecture](docs/ARCHITECTURE.md): components, messages, what is trusted
- [Threat model](docs/THREAT_MODEL.md): attacks, measures and what remains
- [Wiring](docs/DEVICE_WIRING.md): the real boards, pin by pin
- [Pilot plan](docs/PILOT.md): phases and gates
- [Legal basis](docs/LEGAL_BASIS.md): full legal texts (FR/DE) with sources
- [Sources](docs/SOURCES.md): every reused component and reference
- [Open questions](docs/OPEN_QUESTIONS.md): legal uncertainties and technical bottlenecks

## Licence and attribution

Code, documentation and hardware files are licensed under the [Apache License 2.0](LICENSE); the working paper under [CC BY-ND 4.0](docs/paper/LICENSE.md). Keep the [NOTICE](NOTICE) file and credit the author in any copy or derivative work. [TERMS.md](TERMS.md) sets out the attribution rules, Swiss law and the jurisdiction of the courts of Zurich. Contact: robin.lefebvre.zh@gmail.com. Third-party components keep their own licences ([docs/SOURCES.md](docs/SOURCES.md)).

## Author

Robin Lefebvre, Zurich. [github.com/RobinLefebvreZH](https://github.com/RobinLefebvreZH)
