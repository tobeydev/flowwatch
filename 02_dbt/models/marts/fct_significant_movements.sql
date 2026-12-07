select
    tx_hash, log_index, protocol_id, block_timestamp, direction,
    amount_usd, from_address, to_address
from {{ ref('stg_transfers') }}
where amount_usd >= {{ var('significant_usd') }}