select
    tx_hash,
    log_index,
    protocol_id,
    block_number,
    block_timestamp,
    (block_timestamp at time zone 'UTC')::date as flow_date,
    lower(from_address) as from_address,
    lower(to_address)   as to_address,
    direction,
    amount_raw / power(10, {{ var('usdc_decimals') }}) as amount_usd  -- USDC priced at $1
from {{ source('raw', 'raw_transfers') }}