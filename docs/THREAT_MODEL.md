# Threat model

Version 2, 25 December 2026. Written by the project itself, not independently reviewed.

## What AEGIS protects

- **The decision:** no approval without a deliberate physical act on the device.
- **What is seen:** what the device shows is what it signs.
- **The transfer:** what was approved is executed unchanged, once, or not at all.
- **The record:** later changes to a receipt can be detected.

The device, its firmware, its screen and its keys are trusted. The computer, its software, the network and the blockchain provider are not.

## Attacks by the computer or the network

| Attack | Measure | What remains | Test |
|---|---|---|---|
| Replace the receiver before the approval | shown on the device, from its own list | a person who does not read | `test/e2e` |
| Replace it by an unknown address | blocked by the rules | none known | `test/e2e` |
| Raise the amount | shown on the device, limit in the rules | a person who does not read | `test/e2e` |
| Change anything after the approval | the register recovers another signer | none known | `test/e2e`, `test/foundry` |
| Submit an approval twice | transfer number in the register | none known | `test/foundry` |
| Submit an old approval | deadline in the register | valid until the deadline; the device shows it but cannot check it | `test/foundry` |
| Name a false register | pairing confirmed on the device | a person who does not compare the address | `test/e2e` |
| Send the same request again | request numbers kept on the device | forgotten when the state of the device is erased | `test/firmware` |
| Send malformed or endless input | strict parsing, limited line length | errors in MicroPython itself | `test/firmware` |
| Pretend to be the device towards the interface | receipts signed with the known key | first connection: compare the address | `test/js` |
| Suppress requests or approvals | none | the holder notices that nothing happens | |

## Attacks on the device

| Attack | Measure today | What would help |
|---|---|---|
| Read the key over USB | **none** | secure element; no MicroPython console |
| Replace the firmware or the rules | **none** | signed boot of the RP2350, with the key hash in one-time memory |
| Open the case | **none** | lid switch, sealed case |
| Measure timing, current or radiation while signing | **none**: the code is not constant-time | secure element |
| Weak random numbers for the key | `os.urandom` of MicroPython; signatures need no random numbers (RFC 6979) | key created inside a secure element |
| Press the key instead of the holder | **none** | PIN on the device |

Published attacks on the RP2350 show that its own protections are not absolute either ([SOURCES.md](SOURCES.md)).

## Attacks by the issuer

The issuer can refuse to admit an acquirer, or withdraw a holder's eligibility and so freeze a holding. It cannot move one. Whether and when it may refuse is a question of Art. 685b CO, not of the code.
