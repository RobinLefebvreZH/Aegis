# Sources

Only primary or highly reputable sources are used: official legal portals, standard bodies, manufacturers and the maintainers of the code used. Legal texts are listed separately, in full, in [LEGAL_BASIS.md](LEGAL_BASIS.md).

| Source | Role in this project | Link |
|---|---|---|
| ERC-712 (EIP-712) | Structured data that the device signs. It leaves protection against replay to the application, hence transfer number and deadline | [https://eips.ethereum.org/EIPS/eip-712](https://eips.ethereum.org/EIPS/eip-712) |
| ERC-55 | Checksummed spelling of addresses on the screen | [https://eips.ethereum.org/EIPS/eip-55](https://eips.ethereum.org/EIPS/eip-55) |
| ERC-3643 (T-REX) | Standard for restricted securities tokens, planned for Phase 3 | [https://eips.ethereum.org/EIPS/eip-3643](https://eips.ethereum.org/EIPS/eip-3643) |
| RFC 6979 | Deterministic nonces for ECDSA | [https://www.rfc-editor.org/rfc/rfc6979](https://www.rfc-editor.org/rfc/rfc6979) |
| Raspberry Pi, RP2350 product page | Chip of the Pico 2: optional signed boot, protected one-time memory | [https://raspberrypi.com/products/rp2350](https://raspberrypi.com/products/rp2350) |
| Raspberry Pi, Understanding RP2350's security features | White paper on these features | [https://pip-assets.raspberrypi.com/](https://pip-assets.raspberrypi.com/categories/1260-security/documents/RP-009377-WP-1-Understanding%20RP2350_s%20security%20features.pdf) |
| Keysight, RP2350 hardware attacks | Published attacks on these features | [https://www.keysight.com/](https://www.keysight.com/blogs/en/tech/nwvs/2025/03/26/security-highlight-rp2350-hardware-attacks) |
| CMTA, Standard for the tokenization of shares | What happens when a key is lost | [https://cmta.ch/standards/](https://cmta.ch/standards/standard-for-the-tokenization-of-shares-of-swiss-corporations-using-the-distributed-ledger-technology) |
| ATF 146 III 326 | Who bears the loss from fraudulent orders to a bank | [https://servat.unibe.ch/dfr/bge/c3146326.html](https://servat.unibe.ch/dfr/bge/c3146326.html) |
| FINMA, Communication 01/2026 | Risks of holding crypto-based assets, private keys | [https://www.finma.ch/](https://www.finma.ch/en/news/2026/01/20260112-mm-am-01-26/) |
| MicroPython for the Pico 2 | Runtime of the firmware. MIT | [https://micropython.org/download/RPI_PICO2/](https://micropython.org/download/RPI_PICO2/) |
| Node.js crypto module | ECDSA and SHA-256 for checking receipts, backed by OpenSSL | [https://nodejs.org/api/crypto.html](https://nodejs.org/api/crypto.html) |
| forge-std v1.17.0 and Foundry | Contract tests, deployment script and `cast`, which signs with encrypted keystores. MIT or Apache-2.0 | [https://github.com/foundry-rs/forge-std](https://github.com/foundry-rs/forge-std) |
| Fedlex | Official publication platform of Swiss federal law; source of every Swiss legal text | [https://www.fedlex.admin.ch/](https://www.fedlex.admin.ch/) |
| Confidential Travel Rule, Confidential Share Register | Earlier projects of the author: structure of the interface, legal texts read on 2 December 2026 | [https://github.com/RobinLefebvreZH](https://github.com/RobinLefebvreZH) |
| Apache License 2.0 | Licence of this repository | [https://www.apache.org/licenses/LICENSE-2.0](https://www.apache.org/licenses/LICENSE-2.0) |
| Developer Certificate of Origin | Sign-off rule for contributions | [https://developercertificate.org/](https://developercertificate.org/) |
| Gitleaks | Secret scanning in CI (MIT licence) | [https://github.com/gitleaks/gitleaks](https://github.com/gitleaks/gitleaks) |

## Use of AI

The firmware, contract, interface, case and documents were developed with Claude (Anthropic) under the direction of the author, who assembled and tested the hardware. AI-written code and text are not a substitute for the audit and the legal opinion planned in [PILOT.md](PILOT.md).

## Licence compatibility

Own code is Apache-2.0. There is no npm dependency; forge-std is used for contract tests and deployment only. MicroPython is installed separately and not redistributed.
