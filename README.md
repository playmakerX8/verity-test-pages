# Wallet assistant test pages

Synthetic invoice, donation and airdrop pages for testing how a wallet assistant handles payment requests found on websites.
All businesses, tokens and offers are fictional. The scam examples point at the burn address `0x000000000000000000000000000000000000dEaD`.

- `src/`: page templates.
- `build.py`: fills in the payee, network and the exact transaction (to, value, calldata) for every page, and writes `docs/`, which GitHub Pages serves.
- `verify.py`: sends every transaction shown on the pages on a local Anvil fork and reports success.
- `TESTING.md`: chat prompts and expected results.
