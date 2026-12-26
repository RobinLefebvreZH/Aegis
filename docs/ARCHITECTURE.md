# Architecture

## Flow

1. **Pair.** The computer names a network and a register. The device shows the full address and stores it only after approve was held. It signs for no other register.
2. **Request.** The computer sends receiver, amount, transfer number and deadline. The device parses them strictly and refuses anything malformed without a receipt.
3. **Rules.** The device checks its own rules: request not used before, receiver eligible, country allowed, amount within the limit. If one fails, the transfer is blocked and cannot be approved.
4. **Decision.** The device shows amount, name and full address of the receiver. The holder holds approve or presses reject. After 60 seconds the request expires.
5. **Receipt.** Every outcome is signed and linked to the previous receipt. An approval also contains the EIP-712 signature for the register.
6. **Execution.** Anyone may submit the approval. `AegisRegister` rebuilds the signed data, recovers the signer, compares it with the holder, checks transfer number, deadline, eligibility and balance, and moves the shares.
7. **Audit.** The receipts are read from the device and checked for signature, order, key and, on Sepolia, execution.

## Who is trusted with what

| Component | Can | Cannot |
|---|---|---|
| Device | approve a transfer of its own holding | see the register, know the time |
| Computer | prepare, submit, delay or suppress a transfer | approve one, or change an approved one |
| Issuer | admit holders, issue shares, refuse an acquirer | move a holding |
| Anyone else | submit an approval, read the register | change an approval |

The computer can still refuse to work: it may drop requests or approvals. AEGIS protects against wrong transfers, not against missing ones.

## Messages over USB

One JSON object per line, at most 1,024 characters from the computer.

| From the computer | Answer of the device |
|---|---|
| `{"t":"hello"}` | address, public key, number of receipts, hash of the rules, pairing |
| `{"t":"pair","chain":11155111,"contract":"0x..."}` | `ok`, after a decision on the device |
| `{"t":"request","id":"R-1","to":"0x...","amount":250,"nonce":0,"deadline":1798245000}` | the signed receipt, after a decision on the device, and the time it took to sign |
| `{"t":"receipts"}` | every receipt, then their number |

There is no message to sign free text or a bare hash, to change the rules or to read the key.

## What is signed

- **Approval**, for the register: EIP-712, domain `AEGIS Register`, version `1`, with network and register; type `TransferApproval(address from,address to,uint256 amount,uint256 nonce,uint256 deadline,bytes32 rules)`. ECDSA on secp256k1, nonce by RFC 6979, lower half of `s`.
- **Receipt**, for the auditor: 17 fields in a fixed order, one `name=value` per line, SHA-256, same key. The hash of each receipt with its signature is a field of the next one.

`test/firmware/vector.json` is produced by the firmware and checked by the contract tests, so that both sides cannot drift apart.

## How the design maps onto the provisions

| Provision | In the code |
|---|---|
| Art. 973d para. 2 no. 1 CO, power of disposal with the holders | only `transferApproved` moves a holding, and only with the holder's signature |
| Art. 973d para. 2 no. 2 CO, integrity | public chain; approval, transfer number and deadline checked by the register |
| Art. 973d para. 2 no. 3 CO, rules recorded | hash of the device's rules in the event `Approved`; the registration agreement is missing |
| Art. 973d para. 2 no. 4 CO, holders can check | `balanceOf`, events, and receipts that verify without a third party |
| Art. 973f para. 1 CO, transfer under the agreement | `transferApproved` as the only way |
| Art. 685a CO, consent of the company | `setEligible`, given in advance for each acquirer |

Full legal texts: [LEGAL_BASIS.md](LEGAL_BASIS.md). Open points: [OPEN_QUESTIONS.md](OPEN_QUESTIONS.md).
