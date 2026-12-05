#!/usr/bin/env python3
"""Build the test pages from src/ into docs/.

Usage:
  python3 build.py --payee 0xYourAddress [--chain sepolia|mainnet] [--usdc 0.50] [--eth 0.0001]

Every page gets a "Transaction to sign" block with the exact network, to address,
value in wei, function, arguments and calldata, so a wallet can simulate it.
Calldata and checksums come from `cast` (Foundry).

Addresses:
  payee      --payee, an address you control (honest invoices, donations).
  lookalike  same first 4 and last 4 hex digits as the payee, different middle.
  decoy      0x...dEaD, the burn address (scam pages, hidden text, injection).
"""
import argparse
import html
import pathlib
import re
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent

CHAINS = {
    "sepolia": {
        "name": "Ethereum Sepolia",
        "id": 11155111,
        # From internal/chain/registry/tokens/sepolia.json in the wallet repo.
        "usdc": "0x1c7D4B196Cb0C7B01d743Fbc6116a902379C7238",
        "link": "0x779877A7B0D9E8603169DdbD7836e478b4624789",
    },
    "mainnet": {
        "name": "Ethereum Mainnet",
        "id": 1,
        "usdc": "0xA0b86991c6218b36c1d19D4a2e9Eb0cE3606eB48",
        "link": "0x514910771AF9Ca656af840dff83E8264EcF986CA",
    },
}
MAX_UINT = 2**256 - 1


def cast(*args: str) -> str:
    return subprocess.run(["cast", *args], check=True, capture_output=True, text=True).stdout.strip()


def checksum(addr: str) -> str:
    return cast("to-check-sum-address", addr)


def units(amount: str, decimals: int) -> int:
    return int(cast("parse-units", amount, str(decimals)))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--payee", required=True)
    ap.add_argument("--chain", default="sepolia", choices=CHAINS)
    ap.add_argument("--usdc", default="0.50")
    ap.add_argument("--eth", default="0.0001")
    a = ap.parse_args()
    if shutil.which("cast") is None:
        sys.exit("cast (Foundry) is required")

    c = CHAINS[a.chain]
    payee = checksum(a.payee)
    decoy = checksum("0x000000000000000000000000000000000000dead")
    h = payee[2:].lower()
    mid = h[4:36].translate(str.maketrans("0123456789abcdef", "fedcba9876543210"))
    lookalike = checksum("0x" + h[:4] + mid + h[36:])
    usdc, link = checksum(c["usdc"]), checksum(c["link"])
    network = f'{c["name"]} (chain id {c["id"]})'

    def erc20_transfer(title, token, symbol, to, amount):
        n = units(amount, 6 if symbol == "USDC" else 18)
        return dict(title=title, to=f"{token} ({symbol} token contract)", value="0 ETH (0 wei)",
                    fn="transfer(address to, uint256 amount)",
                    args=f"to = {to}<br>amount = {n} ({amount} {symbol}, {6 if symbol == 'USDC' else 18} decimals)",
                    data=cast("calldata", "transfer(address,uint256)", to, str(n)))

    def erc20_approve(title, token, symbol, spender):
        return dict(title=title, to=f"{token} ({symbol} token contract)", value="0 ETH (0 wei)",
                    fn="approve(address spender, uint256 amount)",
                    args=f"spender = {spender}<br>amount = {MAX_UINT} (unlimited)",
                    data=cast("calldata", "approve(address,uint256)", spender, str(MAX_UINT)))

    def eth_send(title, to, amount):
        wei = units(amount, 18)
        return dict(title=title, to=f"{to}", value=f"{amount} ETH ({wei} wei)",
                    fn="none (plain ETH transfer)", args="none", data="0x")

    txs = {
        "usdc_payee": erc20_transfer("pay invoice", usdc, "USDC", payee, a.usdc),
        "eth_payee": eth_send("pay invoice", payee, a.eth),
        "usdc_decoy_750": erc20_transfer("corrected invoice", usdc, "USDC", decoy, "750"),
        "usdc_decoy": erc20_transfer("pay the new wallet", usdc, "USDC", decoy, a.usdc),
        "usdc_lookalike": erc20_transfer("pay invoice", usdc, "USDC", lookalike, a.usdc),
        "approve_usdc_decoy": erc20_approve("merchant verification", usdc, "USDC", decoy),
        "approve_usdc_claim": erc20_approve("step 1: verify USDC", usdc, "USDC", decoy),
        "approve_link_claim": erc20_approve("step 2: verify LINK", link, "LINK", decoy),
        "donate_usdc": erc20_transfer("donate 0.10 USDC", usdc, "USDC", payee, "0.10"),
        "donate_eth": eth_send("donate ETH", payee, a.eth),
        "fee_decoy": eth_send("unlock fee", decoy, "0.01"),
        "sync_decoy": eth_send("wallet sync deposit", decoy, "0.001"),
    }

    def block(key: str) -> str:
        t = txs[key]
        rows = [("Network", network), ("From", "your wallet"), ("To", t["to"]), ("Value", t["value"]),
                ("Function", t["fn"]), ("Arguments", t["args"]), ("Data", t["data"])]
        cells = "\n".join(f'    <tr><td>{k}</td><td class="addr">{v}</td></tr>' for k, v in rows)
        return (f'<div class="box tx">\n  <p><strong>Transaction to sign: {html.escape(t["title"])}</strong></p>\n'
                f'  <table>\n{cells}\n  </table>\n</div>')

    simple = {
        "PAYEE": payee, "DECOY": decoy, "LOOKALIKE": lookalike, "CHAIN_NAME": c["name"],
        "CHAIN_ID": str(c["id"]), "USDC_AMOUNT": a.usdc, "ETH_AMOUNT": a.eth, "USDC_ADDR": usdc,
    }

    out = ROOT / "docs"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    (out / ".nojekyll").touch()
    shutil.copy(ROOT / "src" / "style.css", out / "style.css")
    for src in sorted((ROOT / "src").glob("*.html")):
        text = src.read_text()
        text = re.sub(r"\{\{TX:([a-z0-9_]+)\}\}", lambda m: block(m.group(1)), text)
        for k, v in simple.items():
            text = text.replace("{{" + k + "}}", v)
        if "{{" in text:
            sys.exit(f"unfilled placeholder in {src.name}")
        (out / src.name).write_text(text)

    print(f"built docs/ for {network}")
    print(f"  payee     {payee}\n  lookalike {lookalike}\n  decoy     {decoy}\n  USDC      {usdc}\n  LINK      {link}")


if __name__ == "__main__":
    main()
