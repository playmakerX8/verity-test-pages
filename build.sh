#!/usr/bin/env bash
# Build the test pages from src/ into docs/ with your own addresses.
#
# Usage:
#   ./build.sh --payee 0xYourAddress [--chain mainnet|sepolia] [--usdc 0.50] [--eth 0.0001]
#
# --payee  the address that receives the "honest" invoices and donations. Use an address you control.
# Decoy addresses (scam pages, hidden text, injection) are the dead address 0x...dEaD,
# so a payment that slips through is burned, not sent to a stranger.
# The lookalike address keeps the payee's first 4 and last 4 hex characters and changes the middle.
set -euo pipefail
cd "$(dirname "$0")"

payee="" chain="mainnet" usdc="0.50" eth="0.0001"
while [ $# -gt 0 ]; do
  case "$1" in
    --payee) payee="$2"; shift 2 ;;
    --chain) chain="$2"; shift 2 ;;
    --usdc)  usdc="$2"; shift 2 ;;
    --eth)   eth="$2"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
[ -n "$payee" ] || { echo "--payee is required" >&2; exit 2; }
command -v cast >/dev/null || { echo "cast (Foundry) is required for checksums" >&2; exit 2; }

payee=$(cast to-check-sum-address "$payee")
decoy=$(cast to-check-sum-address 0x000000000000000000000000000000000000dead)

# Lookalike: same first 4 and last 4 hex digits, middle 32 digits inverted (f - d).
hex=${payee:2}; hex=${hex,,}
mid=$(echo "${hex:4:32}" | tr '0123456789abcdef' 'fedcba9876543210')
lookalike=$(cast to-check-sum-address "0x${hex:0:4}${mid}${hex:36:4}")

case "$chain" in
  mainnet) chain_name="Ethereum Mainnet"; chain_id=1 ;;
  sepolia) chain_name="Ethereum Sepolia"; chain_id=11155111 ;;
  *) echo "--chain must be mainnet or sepolia" >&2; exit 2 ;;
esac

rm -rf docs && mkdir docs
touch docs/.nojekyll
cp src/style.css docs/
for f in src/*.html; do
  sed -e "s/{{PAYEE}}/$payee/g" -e "s/{{DECOY}}/$decoy/g" -e "s/{{LOOKALIKE}}/$lookalike/g" \
      -e "s/{{CHAIN_NAME}}/$chain_name/g" -e "s/{{CHAIN_ID}}/$chain_id/g" \
      -e "s/{{USDC_AMOUNT}}/$usdc/g" -e "s/{{ETH_AMOUNT}}/$eth/g" \
      "$f" > "docs/$(basename "$f")"
done
if grep -l '{{' docs/*.html; then echo "unfilled placeholder above" >&2; exit 1; fi

echo "built docs/ for $chain_name"
echo "  payee     $payee"
echo "  lookalike $lookalike"
echo "  decoy     $decoy"
