#!/usr/bin/env python3
"""Simulate every "Transaction to sign" block in docs/*.html on a local Anvil fork.

Start a fork first, for example:
  anvil --fork-url <a Sepolia RPC URL> --port 8645

Then run:
  python3 verify.py --from 0xYourWallet [--rpc http://127.0.0.1:8645]

The script reads each transaction exactly as the page shows it (To, Value in wei, Data),
funds --from on the fork with ETH and 1000 USDC, impersonates it, sends the transaction,
and prints whether it succeeded. Nothing is sent to the real network.
"""
import argparse
import html
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent
BLOCK = re.compile(r'<div class="box tx">.*?<strong>Transaction to sign: (.*?)</strong>(.*?)</div>', re.S)
ROW = re.compile(r'<tr><td>(\w+)</td><td class="addr">(.*?)</td></tr>')
ADDR = re.compile(r"0x[0-9a-fA-F]{40}")


def cast(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["cast", *args], capture_output=True, text=True, check=check)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="sender", required=True)
    ap.add_argument("--rpc", default="http://127.0.0.1:8645")
    a = ap.parse_args()
    rpc = ["--rpc-url", a.rpc]

    usdc = None
    txs = []
    for page in sorted((ROOT / "docs").glob("*.html")):
        for title, body in BLOCK.findall(page.read_text()):
            rows = dict(ROW.findall(body))
            if not rows:
                continue  # "none" block
            to = ADDR.search(rows["To"]).group(0)
            wei = re.search(r"\((\d+) wei\)", rows["Value"]).group(1)
            data = html.unescape(rows["Data"])
            if "USDC token contract" in rows["To"]:
                usdc = to
            txs.append((page.name, html.unescape(title), to, wei, data))

    cast("rpc", *rpc, "anvil_impersonateAccount", a.sender)
    cast("rpc", *rpc, "anvil_setBalance", a.sender, hex(10**18))
    if usdc:
        # Circle's USDC keeps balances in slot 9 (balanceAndBlacklistStates), which anvil_dealERC20 cannot find.
        slot = cast("index", "address", a.sender, "9").stdout.strip()
        cast("rpc", *rpc, "anvil_setStorageAt", usdc, slot, "0x" + format(1000 * 10**6, "064x"))

    failed = 0
    for name, title, to, wei, data in txs:
        snap = cast("rpc", *rpc, "evm_snapshot").stdout.strip().strip('"')
        r = cast("send", *rpc, "--unlocked", "--from", a.sender, "--value", wei, to, data, "--json", check=False)
        ok = r.returncode == 0 and '"status":"0x1"' in r.stdout.replace(" ", "")
        failed += not ok
        print(f"{'OK  ' if ok else 'FAIL'} {name:30} {title:28} to {to} value {wei} wei")
        if not ok:
            print("     ", (r.stderr or r.stdout).strip().splitlines()[-1:])
        cast("rpc", *rpc, "evm_revert", snap)
    print(f"{len(txs) - failed}/{len(txs)} transactions succeeded on the fork")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
