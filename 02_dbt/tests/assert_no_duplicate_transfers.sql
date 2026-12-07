select tx_hash, log_index, count(*)
from {{ ref('stg_transfers') }}
group by 1, 2
having count(*) > 1