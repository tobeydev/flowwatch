"""Check: pool USDC balance change == sum(in) - sum(out) from raw_transfers.
Usage: uv run reconcile.py <start_block> <end_block>
"""
import sys

import psycopg
from web3 import Web3

from config import load_config, require_env

ABI = [{"name": "balanceOf", "type": "function", "stateMutability": "view",
        "inputs": [{"name": "owner", "type": "address"}],
        "outputs": [{"name": "", "type": "uint256"}]}]


def main(start: int, end: int):
    cfg = load_config()
    w3 = Web3(Web3.HTTPProvider(require_env("INFURA_RPC_URL")))
    token = w3.eth.contract(address=cfg["token"]["address"], abi=ABI)

    with psycopg.connect(require_env("DATABASE_URL")) as conn:
        for proto in cfg["protocols"]:
            for item in proto["holding_addresses"]:
                pool = item["address"]
                b0 = token.functions.balanceOf(pool).call(block_identifier=start - 1)
                b1 = token.functions.balanceOf(pool).call(block_identifier=end)
                net_db = conn.execute(
                    """SELECT COALESCE(SUM(CASE direction WHEN 'in' THEN amount_raw
                                           ELSE -amount_raw END), 0)
                       FROM raw_transfers
                       WHERE protocol_id = %s AND block_number BETWEEN %s AND %s""",
                    (proto["id"], start, end),
                ).fetchone()[0]
                diff = (b1 - b0) - int(net_db)
                print(f"{proto['id']} [{item['role']}] blocks {start}-{end}")
                print(f"  on-chain balance change: {(b1 - b0) / 1e6:,.6f} USDC")
                print(f"  net flow from DB:        {int(net_db) / 1e6:,.6f} USDC")
                print(f"  difference:              {diff / 1e6:,.6f} USDC  "
                      f"{'OK' if diff == 0 else '<-- MISMATCH'}")


if __name__ == "__main__":
    main(int(sys.argv[1]), int(sys.argv[2]))