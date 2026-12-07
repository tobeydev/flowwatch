with daily as (
    select * from {{ ref('fct_protocol_flows_daily') }}
),
stats as (
    select
        *,
        avg(net_flow_usd)         over w as mean_30d,
        stddev_samp(net_flow_usd) over w as std_30d,
        count(*)                  over w as days_in_window
    from daily
    window w as (
        partition by protocol_id order by flow_date
        rows between 30 preceding and 1 preceding
    )
)
select
    protocol_id, flow_date, net_flow_usd, mean_30d, std_30d,
    (net_flow_usd - mean_30d) / nullif(std_30d, 0) as zscore,
    abs((net_flow_usd - mean_30d) / nullif(std_30d, 0)) >= {{ var('z_threshold') }} as is_unusual
from stats
where days_in_window >= 7