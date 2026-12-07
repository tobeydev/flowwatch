"""Extract USDC Transfer events to/from tracked protocol addresses into Postgres.

Examples:
  uv run extract_transfers.py --from-block 24000000 --to-block 24000199
  uv run extract_transfers.py --days 40        # backfill the last 40 days
  uv run extract_transfers.py                  # resume from last processed block
"""
import argparse
import time
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from web3 import Web3

from config import load_config, require_env

TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
CONFIRMATIONS = 12          # stay behind head to avoid reorgs
BLOCKS_PER_DAY = 7200       # approx, used only to translate --days into blocks
SCHEMA = Path(__file__).resolve().parent / "schema.sql"


def hx(b) -> str:
    """HexBytes -> 0x-prefixed hex string, regardless of hexbytes version."""
    return "0x" + b.hex().removeprefix("0x")


def addr_topic(address: str) -> str:
    return "0x" + "0" * 24 + address[2:].lower()


def get_logs_retry(w3, params, attempts=5):
    for i in range(attempts):
        try:
            return w3.eth.get_logs(params)
        except Exception as e:  # noqa: BLE001
            msg = str(e).lower()
            if "10000" in msg or "more than" in msg or "range" in msg or "limit" in msg:
                raise OverflowError(msg)          # caller shrinks the chunk
            if i == attempts - 1:
                raise
            time.sleep(2 ** i)


def fetch_chunk(w3, token, pool, start, end):
    """Transfers out of the pool and into the pool for blocks [start, end]."""
    topic = addr_topic(pool)
    logs = []
    for topics, direction in (
        ([TRANSFER_TOPIC, topic, None], "out"),
        ([TRANSFER_TOPIC, None, topic], "in"),
    ):
        found = get_logs_retry(w3, {
            "fromBlock": start, "toBlock": end, "address": token, "topics": topics,
        })
        logs += [(log, direction) for log in found]
    return logs


def block_timestamps(w3, conn, numbers):
    """Return {block_number: datetime}, fetching only blocks not cached in the DB."""
    numbers = sorted(set(numbers))
    if not numbers:
        return {}
    rows = conn.execute(
        "SELECT block_number, block_timestamp FROM blocks WHERE block_number = ANY(%s)",
        (numbers,),
    ).fetchall()
    result = dict(rows)
    for n in numbers:
        if n not in result:
            ts = w3.eth.get_block(n)["timestamp"]
            result[n] = datetime.fromtimestamp(ts, tz=timezone.utc)
            conn.execute(
                "INSERT INTO blocks VALUES (%s, %s) ON CONFLICT DO NOTHING", (n, result[n])
            )
    return result


def process(w3, conn, protocol_id, token, pool, start, end, chunk):
    cur = start
    total_logs = 0
    while cur <= end:
        hi = min(cur + chunk - 1, end)
        try:
            logs = fetch_chunk(w3, token, pool, cur, hi)
        except OverflowError:
            chunk = max(1, chunk // 2)
            print(f"  too many results, shrinking chunk to {chunk} blocks")
            continue

        stamps = block_timestamps(w3, conn, [l["blockNumber"] for l, _ in logs])
        rows = []
        for log, direction in logs:
            sender = Web3.to_checksum_address("0x" + hx(log["topics"][1])[-40:])
            recipient = Web3.to_checksum_address("0x" + hx(log["topics"][2])[-40:])
            if sender == recipient:
                continue                      # self-transfer, no capital movement
            rows.append((
                hx(log["transactionHash"]), log["logIndex"], protocol_id, token,
                log["blockNumber"], stamps[log["blockNumber"]], sender, recipient,
                int.from_bytes(log["data"], "big"), direction,
            ))
        with conn.cursor() as c:
            c.executemany(
                """INSERT INTO raw_transfers
                   (tx_hash, log_index, protocol_id, token_address, block_number,
                    block_timestamp, from_address, to_address, amount_raw, direction)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                   ON CONFLICT (tx_hash, log_index) DO NOTHING""",
                rows,
            )
            inserted = c.rowcount
        conn.execute(
            """INSERT INTO ingestion_state (protocol_id, last_block_processed)
               VALUES (%s, %s)
               ON CONFLICT (protocol_id) DO UPDATE
               SET last_block_processed = EXCLUDED.last_block_processed, updated_at = now()""",
            (protocol_id, hi),
        )
        conn.commit()                         # one commit per chunk = safe to resume
        total_logs += len(rows)
        print(f"  blocks {cur}-{hi}: {len(rows)} fetched, {inserted} new")
        cur = hi + 1
    return total_logs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-block", type=int)
    ap.add_argument("--to-block", type=int)
    ap.add_argument("--days", type=int, help="backfill this many days up to safe head")
    ap.add_argument("--chunk", type=int, default=2000)
    args = ap.parse_args()

    cfg = load_config()
    w3 = Web3(Web3.HTTPProvider(require_env("INFURA_RPC_URL")))
    assert w3.is_connected(), "cannot connect to RPC"
    safe_head = w3.eth.block_number - CONFIRMATIONS
    token = cfg["token"]["address"]

    with psycopg.connect(require_env("DATABASE_URL")) as conn:
        conn.execute(SCHEMA.read_text())
        conn.commit()

        for proto in cfg["protocols"]:
            pid = proto["id"]
            end = min(args.to_block or safe_head, safe_head)
            if args.from_block is not None:
                start = args.from_block
            elif args.days:
                start = safe_head - args.days * BLOCKS_PER_DAY
            else:
                row = conn.execute(
                    "SELECT last_block_processed FROM ingestion_state WHERE protocol_id=%s",
                    (pid,),
                ).fetchone()
                if not row:
                    raise SystemExit("No saved state: pass --from-block or --days first")
                start = row[0] + 1

            for item in proto["holding_addresses"]:
                print(f"{pid} [{item['role']}]: blocks {start}-{end}")
                n = process(w3, conn, pid, token, item["address"], start, end, args.chunk)
                print(f"  done, {n} transfers fetched")


if __name__ == "__main__":
    main()