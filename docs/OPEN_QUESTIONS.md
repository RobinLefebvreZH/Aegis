# Open questions and bottlenecks

This list is meant to be read before each milestone. Items are removed only when answered with a source.

## Legal

- Does a separate device add anything to the "technical means" of Art. 973d para. 2 no. 1 CO, or does any key held by the holder suffice?
- Which "appropriate technical and organisational measures" (Art. 973d para. 2 no. 2 CO) concern the holder's own key rather than the register? Who bears the risk when the holder's computer is compromised and the register worked as described?
- An acquirer in good faith is protected even if the seller could not dispose (Art. 973e para. 3 CO). Does that cover a transfer signed under deception, and does a receipt of the device help to prove what the holder saw?
- The list of eligible holders gives the consent of the company in advance (Art. 685a CO). Can an automatic refusal by the device or the register satisfy Art. 685b CO, which ties a refusal to stated grounds or to an offer to take over the shares?
- How would a cancellation under Art. 973h CO be carried out in a register whose issuer cannot move holdings, without giving the issuer that power?
- What does the issuer have to tell acquirers about the device under Art. 973i CO?
- The signature is not a qualified electronic signature (Art. 14 para. 2bis CO). It moves the shares under Art. 973f CO; where the law or the articles ask for written form, it does not replace it.
- Can the issuer's right to withdraw eligibility freeze a holding without a legal ground?

## Technical

- An approval that is not executed stays valid until its deadline. Thirty minutes is long; how short can it be?
- Secure element: only chips that support secp256k1 fit the register. This has to be confirmed in the data sheet of the exact variant before one is bought. None is connected yet.
- Signed boot and one-time memory of the RP2350 need firmware in C or Rust instead of MicroPython.
- What does a person really compare on a small screen? In the first round of the pilot, two changed transfers were approved although the device displayed them correctly.
- The device trusts its own list of names. Who maintains it, and how is a change approved?

## Common to all projects

- **Audit before any real use.** Own code is small on purpose so that an audit stays affordable, but it has not been audited.
- **Legislation moves.** The legal texts in `LEGAL_BASIS.md` are dated. Re-check them on Fedlex before relying on them.
- **No personal data in this repository, ever,** including in tests, issues and pull requests.
- **Terms under Swiss law.** A choice of law and forum binds a person only if it was agreed. Publishing terms next to an open-source licence may not bind every user, in particular consumers and users domiciled in the EU or EFTA, where international conventions can apply.
- **Mainnet and licensing.** Running a pilot with third-party participants or assets can require a licence or make the operator a financial intermediary. The pilot stays on own test assets until this is clarified.
