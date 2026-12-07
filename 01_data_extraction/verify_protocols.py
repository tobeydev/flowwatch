"""Verify protocol addresses in config/protocols.yaml against Ethereum mainnet."""
import os
import sys
from pathlib import Path

import yaml
from dotenv import load_dotenv
from web3 import Web3

load_dotenv()

CONFIG = Path(__file__).resolve().parent.parent / "config" / "protocols.yaml"

ERC20_ABI = [
    {"name": "balanceOf", "type": "function", "stateMutability": "view",
     "inputs": [{"name": "owner", "type": "address"}],
     "outputs": [{"name": "", "type": "uint256"}]},
    {"name": "decimals", "type": "function", "stateMutability": "view",
     "inputs": [], "outputs": [{"name": "", "type": "uint8"}]},
    {"name": "symbol", "type": "function", "stateMutability": "view",
     "inputs": [], "outputs": [{"name": "", "type": "string"}]},
]


def main() -> int:
    rpc_url = os.environ.get("INFURA_RPC_URL")
    if not rpc_url:
        print("INFURA_RPC_URL is not set in .env")
        return 1

    w3 = Web3(Web3.HTTPProvider(rpc_url))
    if not w3.is_connected():
        print("Could not connect to RPC")
        return 1

    cfg = yaml.safe_load(CONFIG.read_text())
    if w3.eth.chain_id != cfg["chain_id"]:
        print(f"Wrong chain: expected {cfg['chain_id']}, got {w3.eth.chain_id}")
        return 1

    token_addr = Web3.to_checksum_address(cfg["token"]["address"])
    token = w3.eth.contract(address=token_addr, abi=ERC20_ABI)

    # Sanity-check the token itself
    symbol, decimals = token.functions.symbol().call(), token.functions.decimals().call()
    assert symbol == cfg["token"]["symbol"], f"Token symbol mismatch: {symbol}"
    assert decimals == cfg["token"]["decimals"], f"Decimals mismatch: {decimals}"
    print(f"Token OK: {symbol} ({decimals} decimals) at {token_addr}\n")

    failures = 0
    print(f"{'protocol':28} {'role':14} {'contract?':10} {'USDC balance':>18}")
    print("-" * 74)
    for proto in cfg["protocols"]:
        for item in proto["holding_addresses"]:
            addr = Web3.to_checksum_address(item["address"])  # raises if malformed
            is_contract = len(w3.eth.get_code(addr)) > 0
            balance = token.functions.balanceOf(addr).call() / 10 ** decimals
            ok = is_contract and balance > 0
            failures += not ok
            flag = "" if ok else "  <-- CHECK"
            print(f"{proto['id']:28} {item['role']:14} {str(is_contract):10} "
                  f"{balance:>18,.2f}{flag}")

    print("\nAll addresses passed." if not failures else f"\n{failures} address(es) need checking.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())