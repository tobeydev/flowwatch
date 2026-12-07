SELECT direction, count(*), sum(amount_raw)/1e6 AS usdc
FROM raw_transfers GROUP BY direction;