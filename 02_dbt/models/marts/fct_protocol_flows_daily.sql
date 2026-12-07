select
    protocol_id,
    flow_date,
    sum(case when direction = 'in'  then amount_usd else 0 end)  as inflow_usd,
    sum(case when direction = 'out' then amount_usd else 0 end)  as outflow_usd,
    sum(case when direction = 'in'  then amount_usd else -amount_usd end) as net_flow_usd,
    sum(amount_usd)                                              as gross_volume_usd,
    count(*)                                                     as transfer_count
from {{ ref('stg_transfers') }}
group by 1, 2