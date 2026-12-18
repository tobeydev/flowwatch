import os
import time
from datetime import date, timedelta

import altair as alt
import pandas as pd
import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()


def _setting(key: str, default: str) -> str:
    """Read config from env first, then Streamlit Cloud secrets."""
    value = os.getenv(key)
    if not value:
        try:
            value = st.secrets.get(key)
        except Exception:
            value = None
    return str(value).rstrip("/") if value else default


st.set_page_config(page_title="FlowWatch", layout="wide")
API_URL = _setting("FLOWWATCH_API_URL", "http://localhost:8000")
st.title("FlowWatch Dashboard")
st.caption("Deterministic onchain capital-flow / liquidity intelligence (Envio + Postgres + FastAPI).")

st.markdown(
    """
**What FlowWatch does:** FlowWatch indexes Ethereum onchain events with Envio HyperIndex, values
them in USD using daily token prices, and turns them into deterministic capital-flow and liquidity
metrics. The same database powers this dashboard, a FastAPI backend, and an MCP server for AI agents.

**Current scope:** liquidity add/remove events for 5 tracked Uniswap V3 Ethereum pools, plus Ethena
USDe/USDtb mint/burn-proxy transfers (zero-address). Inflow, outflow, and net flow are computed from
indexed events; TVL snapshots come from DefiLlama and are reported separately from net capital flow.
"""
)

with st.sidebar:
    st.header("Settings")
    api_url = st.text_input("API URL", API_URL)
    protocol = st.selectbox("Protocol", ["all", "uniswap_v3", "ethena_usde", "ethena_usdtb"], index=0)
    days = st.slider("Lookback days (data-relative)", min_value=7, max_value=90, value=30, step=1)
    min_usd = st.number_input("Min USD (major txs)", min_value=0.0, value=10000.0, step=1000.0)
    st.markdown("---")
    st.markdown("**Scope note:** Uniswap V3 = 5 tracked Ethereum pools. Ethena = USDe/USDtb mint/burn-proxy transfers (zero-address). TVL is DefiLlama (separate from net flow).")


def api_get(path: str, params: dict | None = None):
    """GET the API with retries so free-tier cold starts don't break the page."""
    url = f"{api_url}{path}"
    timeout = int(_setting("FLOWWATCH_API_TIMEOUT", "120"))
    attempts = int(_setting("FLOWWATCH_API_ATTEMPTS", "4"))
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            r = requests.get(url, params=params, timeout=timeout)
            if r.status_code in (502, 503, 504):
                raise requests.HTTPError(
                    f"API returned {r.status_code} (probably waking up)", response=r
                )
            r.raise_for_status()
            return r.json()
        except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as exc:
            last_error = exc
            if attempt < attempts - 1:
                time.sleep(min(5 * 2**attempt, 30))
    assert last_error is not None
    raise last_error


@st.cache_data(ttl=60)
def load_json(path: str, params_tuple: tuple[tuple[str, str], ...]):
    params = dict(params_tuple)
    return api_get(path, params=params)


def load(path: str, **params):
    # convert params for cache key
    clean = {}
    for k, v in params.items():
        if v is None or v == "":
            continue
        clean[k] = str(v)
    return load_json(path, tuple(sorted(clean.items())))


# Health
col_a, col_b, col_c, col_d = st.columns(4)
try:
    health = api_get("/health")
    col_a.success(f"API: {health.get('status','ok')}")
except Exception as e:
    st.error(f"Cannot reach API at {api_url}. Start FastAPI first. Error: {e}")
    st.stop()

# Load data
flows = load("/flows/protocol", protocol=protocol, limit=5000)
flows_rows = flows.get("data", [])
flows_df = pd.DataFrame(flows_rows)
if not flows_df.empty:
    flows_df["date"] = pd.to_datetime(flows_df["date"])
    for c in ["inflow_usd", "outflow_usd", "net_flow_usd", "gross_flow_usd"]:
        flows_df[c] = pd.to_numeric(flows_df[c], errors="coerce")
    max_date = flows_df["date"].max()
    freshness_days = (
        pd.Timestamp.now(tz="UTC").normalize().tz_localize(None) - max_date
    ).days
    if freshness_days > 2:
        st.warning(
            f"Flow data ends {max_date.date()} ({freshness_days} days ago). "
            "The hosted snapshot may not have refreshed yet."
        )
    else:
        st.caption(f"Flow data through {max_date.date()} (UTC).")
    start_date = max_date - pd.Timedelta(days=days - 1)
    fdf = flows_df[flows_df["date"] >= start_date].copy()
else:
    fdf = flows_df

col_b.metric("Flow rows (filtered)", len(fdf))
col_c.metric("Window days", days)
col_d.metric("Protocol", protocol)

# Top summary
st.subheader("Flows overview (data-relative window)")
if fdf.empty:
    st.info("No flow data for selected filters.")
else:
    # aggregate by date
    daily = (
        fdf.groupby("date", as_index=False)[["inflow_usd", "outflow_usd", "net_flow_usd", "gross_flow_usd"]]
        .sum()
        .sort_values("date")
    )
    daily = daily.fillna(0.0)
    daily["outflow_usd_signed"] = -daily["outflow_usd"].abs()

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Inflow USD (sum)", f"${daily['inflow_usd'].sum():,.2f}")
    m2.metric("Outflow USD (sum)", f"-${daily['outflow_usd'].abs().sum():,.2f}")
    m3.metric("Net flow USD (sum)", f"${daily['net_flow_usd'].sum():,.2f}")
    m4.metric("Gross flow USD (sum)", f"${daily['gross_flow_usd'].sum():,.2f}")

    # Inflow/outflow as bars (outflow plotted negative), net flow as a line.
    # Every mark carries all three metrics so a single hover shows them together.
    bars = pd.concat(
        [
            daily.assign(flow_type="Inflow", bar_usd=daily["inflow_usd"].abs()),
            daily.assign(flow_type="Outflow", bar_usd=daily["outflow_usd_signed"]),
        ],
        ignore_index=True,
    )

    hover_tooltip = [
        alt.Tooltip("date:T", title="Date", format="%Y-%m-%d"),
        alt.Tooltip("inflow_usd:Q", title="Inflow USD", format="$,.2f"),
        alt.Tooltip("outflow_usd_signed:Q", title="Outflow USD", format="$,.2f"),
        alt.Tooltip("net_flow_usd:Q", title="Net flow USD", format="$,.2f"),
    ]

    x_encoding = alt.X(
        "date:T",
        timeUnit="yearmonthdate",
        title=None,
        axis=alt.Axis(format="%b %d", grid=False, labelAngle=-45),
    )

    bars_layer = (
        alt.Chart(bars)
        .mark_bar()
        .encode(
            x=x_encoding,
            y=alt.Y("bar_usd:Q", title="USD", axis=alt.Axis(format="~s", grid=True)),
            color=alt.Color(
                "flow_type:N",
                title=None,
                scale=alt.Scale(domain=["Inflow", "Outflow"], range=["#29b09d", "#ff4b4b"]),
                legend=alt.Legend(orient="bottom", title=None),
            ),
            tooltip=hover_tooltip,
        )
    )

    net_layer = (
        alt.Chart(daily)
        .mark_line(color="#83c9ff", strokeWidth=2, point=alt.OverlayMarkDef(size=45, filled=True))
        .encode(
            x=x_encoding,
            y=alt.Y("net_flow_usd:Q"),
            color=alt.value("#83c9ff"),
            tooltip=hover_tooltip,
        )
    )

    zero_line = (
        alt.Chart(pd.DataFrame({"y": [0]}))
        .mark_rule(color="rgba(128,128,128,0.6)", strokeWidth=1)
        .encode(y="y:Q")
    )

    chart = (
        alt.layer(bars_layer, zero_line, net_layer)
        .resolve_scale(y="shared")
        .properties(height=380)
    )
    st.altair_chart(chart, use_container_width=True)
    st.caption("Bars: daily inflow (positive) and outflow (negative). Line: daily net flow (inflow - outflow). Hover any bar or line point for all three values.")

    with st.expander("Flow rows (daily, by entity)"):
        show = fdf.sort_values(["date", "protocol", "entity_label"], ascending=[False, True, True])
        st.dataframe(show, use_container_width=True)

# Top outflows
st.subheader("Largest outflows (last N days)")
try:
    top = load("/flows/top-outflows", days=days, protocol=protocol, limit=20)
    top_df = pd.DataFrame(top.get("data", []))
    if not top_df.empty:
        for c in ["inflow_usd", "outflow_usd", "net_flow_usd", "gross_flow_usd"]:
            top_df[c] = pd.to_numeric(top_df[c], errors="coerce")
        for c in ["inflow_event_count", "outflow_event_count"]:
            top_df[c] = pd.to_numeric(top_df[c], errors="coerce").fillna(0).astype(int)

        # This section is outflow-focused: only show outflow columns in the main
        # table and keep inflow/net/gross context in an expander below.
        outflow_table = top_df.sort_values("outflow_usd", ascending=False).copy()
        outflow_table["window"] = (
            outflow_table["window_start"].astype(str) + " → " + outflow_table["window_end"].astype(str)
        )
        st.dataframe(
            outflow_table[
                ["protocol", "entity_label", "entity_address", "outflow_usd", "outflow_event_count", "window"]
            ],
            use_container_width=True,
            hide_index=True,
            column_config={
                "protocol": st.column_config.TextColumn("Protocol"),
                "entity_label": st.column_config.TextColumn("Entity"),
                "entity_address": st.column_config.TextColumn("Address"),
                "outflow_usd": st.column_config.NumberColumn("Outflow USD", format="$%.0f"),
                "outflow_event_count": st.column_config.NumberColumn("Outflow events", format="%d"),
                "window": st.column_config.TextColumn("Window (UTC)"),
            },
        )
        st.caption(
            "Ranked by gross outflow (USD). For Ethena this is zero-address burn-proxy transfers; "
            "for Uniswap V3 it is Burn (liquidity removed) events. Gross outflow is not the same as net flow."
        )

        with st.expander("Context: inflow / net / gross for the same entities"):
            st.dataframe(
                top_df[
                    [
                        "protocol",
                        "entity_label",
                        "inflow_usd",
                        "outflow_usd",
                        "net_flow_usd",
                        "gross_flow_usd",
                        "inflow_event_count",
                        "outflow_event_count",
                        "window_start",
                        "window_end",
                    ]
                ],
                use_container_width=True,
                hide_index=True,
                column_config={
                    "inflow_usd": st.column_config.NumberColumn("Inflow USD", format="$%.0f"),
                    "outflow_usd": st.column_config.NumberColumn("Outflow USD", format="$%.0f"),
                    "net_flow_usd": st.column_config.NumberColumn("Net flow USD", format="$%.0f"),
                    "gross_flow_usd": st.column_config.NumberColumn("Gross flow USD", format="$%.0f"),
                },
            )

        # Include a short address so same-symbol pools (e.g. two USDC/WETH pools) stay distinct.
        chart_labels = (
            top_df["entity_label"].fillna("")
            + " · "
            + top_df["entity_address"].fillna("").str[:6]
            + "…"
            + top_df["entity_address"].fillna("").str[-4:]
        )
        outflow_chart_df = (
            pd.DataFrame({"entity": chart_labels, "outflow_usd": top_df["outflow_usd"].values})
            .sort_values("outflow_usd", ascending=False)
            .reset_index(drop=True)
        )
        outflow_bars = (
            alt.Chart(outflow_chart_df)
            .mark_bar(color="#ff4b4b")
            .encode(
                x=alt.X("outflow_usd:Q", title="Outflow USD", axis=alt.Axis(format="$,.0f")),
                y=alt.Y("entity:N", title=None, sort="-x", axis=alt.Axis(labelLimit=260)),
                tooltip=[
                    alt.Tooltip("entity:N", title="Entity"),
                    alt.Tooltip("outflow_usd:Q", title="Outflow USD", format="$,.0f"),
                ],
            )
            .properties(height=max(200, 26 * len(outflow_chart_df)))
        )
        st.altair_chart(outflow_bars, use_container_width=True)
    else:
        st.info("No top outflow rows.")
except Exception as e:
    st.warning(f"Could not load top outflows: {e}")

# TVL comparison (full width)
st.subheader("TVL comparison (DefiLlama)")
try:
    tvl = load("/tvl/compare", days=days)
    summary = pd.DataFrame(tvl.get("data", {}).get("summary", []))
    series = pd.DataFrame(tvl.get("data", {}).get("series", []))
    if not summary.empty:
        for c in ["start_tvl_usd", "end_tvl_usd", "tvl_change_usd", "tvl_change_pct"]:
            summary[c] = pd.to_numeric(summary[c], errors="coerce")
        st.dataframe(
            summary,
            use_container_width=True,
            hide_index=True,
            column_config={
                "protocol": st.column_config.TextColumn("Protocol"),
                "scope": st.column_config.TextColumn("Scope"),
                "source": st.column_config.TextColumn("Source"),
                "start_date": st.column_config.TextColumn("Start date"),
                "end_date": st.column_config.TextColumn("End date"),
                "start_tvl_usd": st.column_config.NumberColumn("Start TVL", format="$%.0f"),
                "end_tvl_usd": st.column_config.NumberColumn("End TVL", format="$%.0f"),
                "tvl_change_usd": st.column_config.NumberColumn("TVL change", format="$%.0f"),
                "tvl_change_pct": st.column_config.NumberColumn("TVL change %", format="%.2f%%"),
            },
        )
    if not series.empty:
        series["date"] = pd.to_datetime(series["date"])
        series["tvl_usd"] = pd.to_numeric(series["tvl_usd"], errors="coerce")
        pivot = (
            series.pivot_table(index="date", columns="protocol", values="tvl_usd", aggfunc="last")
            .sort_index()
            .ffill()
            .bfill()
        )
        protocol_cols = list(pivot.columns)
        wide = pivot.reset_index()

        # Long form for the lines, but every row carries both series so one hover
        # can show Ethena and Uniswap V3 values together.
        tvl_parts = []
        for proto in protocol_cols:
            part = pd.DataFrame(
                {"date": wide["date"], "protocol": proto, "tvl_usd": wide[proto]}
            )
            for other in protocol_cols:
                part[other] = wide[other]
            tvl_parts.append(part)
        tvl_long = pd.concat(tvl_parts, ignore_index=True)

        protocol_labels = {
            "ethena": "Ethena (total protocol)",
            "uniswap_v3": "Uniswap V3 (Ethereum)",
        }
        tvl_tooltip = [alt.Tooltip("date:T", title="Date", format="%Y-%m-%d")]
        for proto in protocol_cols:
            tvl_tooltip.append(
                alt.Tooltip(
                    f"{proto}:Q",
                    title=protocol_labels.get(proto, proto),
                    format="$,.0f",
                )
            )

        tvl_chart = (
            alt.Chart(tvl_long)
            .mark_line(strokeWidth=2, point=alt.OverlayMarkDef(size=35, filled=True))
            .encode(
                x=alt.X(
                    "date:T",
                    title=None,
                    axis=alt.Axis(format="%b %d", grid=False, labelAngle=-45),
                ),
                y=alt.Y(
                    "tvl_usd:Q",
                    title="TVL (USD)",
                    axis=alt.Axis(format="$,.0f", grid=True, tickCount=6),
                ),
                color=alt.Color(
                    "protocol:N",
                    title=None,
                    scale=alt.Scale(
                        domain=protocol_cols,
                        range=["#83c9ff", "#ffd16a"][: len(protocol_cols)],
                    ),
                    legend=alt.Legend(orient="bottom", title=None),
                ),
                tooltip=tvl_tooltip,
            )
            .properties(height=380)
        )
        st.altair_chart(tvl_chart, use_container_width=True)
    st.caption(
        "TVL is DefiLlama-sourced and is not the same as net capital flow. "
        "Ethena = total protocol TVL; Uniswap V3 = Ethereum-chain TVL."
    )
except Exception as e:
    st.warning(f"Could not load TVL comparison: {e}")

# Unusual movements (full width)
st.subheader("Unusual movements (rule-based)")
uc1, uc2 = st.columns([2, 3])
with uc1:
    metric = st.selectbox("Metric", ["outflow_usd", "inflow_usd", "net_outflow_usd", "gross_flow_usd"], index=0)
with uc2:
    z = st.slider("Z-score threshold", 1.0, 5.0, 2.0, 0.5)

with st.expander("How this works"):
    st.markdown(
        """
        **Purpose:** flags days when an entity moved unusually compared with *its own* recent
        history. It is a deterministic rule (no ML/LLM), not a claim of manipulation or impact.

        **Metric options**
        - `outflow_usd` — gross outflow that day (default)
        - `inflow_usd` — gross inflow that day
        - `net_outflow_usd` — `max(outflow - inflow, 0)` (net draining days only)
        - `gross_flow_usd` — `inflow + outflow` (total activity)

        **The rule** (baseline = previous 30 calendar days per entity, excluding the current day):

        ```text
        baseline_mean   = average(metric over previous 30 days)
        baseline_stddev = standard deviation of those days
        threshold       = baseline_mean + z * baseline_stddev
        zscore          = (today_value - baseline_mean) / baseline_stddev

        flag if: today_value > threshold
        ```

        It is **one-sided**: only unusually high values are flagged. Days with fewer than 14 prior
        observations, values below $1,000, or zero variance are ignored.

        **Z-score threshold** controls how many standard deviations above normal a day must be:
        lower = more sensitive/noisier, higher = stricter/fewer alerts. Default `2.0` ≈ top 2–3%
        for roughly normal data. Example: mean $5M, stddev $1M, z=2 → threshold $7M; a $9M day
        has `zscore = 4.0` and is flagged.

        **Reading the table:** `zscore` = how many standard deviations above normal;
        `threshold_value` = the cutoff; `baseline_percentile` = share of prior days at or below
        today's value (e.g. 0.97 = higher than 97% of them). Rows are sorted by `zscore` descending.

        **Caveat:** “unusual” means unusual for that entity, not versus other protocols. The
        mean/stddev are sensitive to past outliers, so treat this as an investigation signal.
        """
    )

try:
    alerts = load(
        "/alerts/unusual-movements",
        protocol=protocol,
        metric=metric,
        lookback_days=30,
        min_history_days=14,
        zscore_threshold=z,
        min_usd=1000,
        limit=50,
    )
    alerts_df = pd.DataFrame(alerts.get("data", []))
    if not alerts_df.empty:
        for c in ["metric_value", "baseline_mean", "baseline_stddev", "baseline_percentile", "zscore", "threshold_value", "inflow_usd", "outflow_usd", "net_flow_usd", "gross_flow_usd"]:
            if c in alerts_df.columns:
                alerts_df[c] = pd.to_numeric(alerts_df[c], errors="coerce")
        st.dataframe(alerts_df, use_container_width=True)
    else:
        st.info("No unusual movements flagged for current filters.")
    st.caption("Rule: metric_value > mean(previous 30d) + z * stddev(previous 30d).")
except Exception as e:
    st.warning(f"Could not load alerts: {e}")

# Major transactions
st.subheader("Major transactions / events (evidence)")
try:
    tx = load("/transactions/major", days=days, protocol=protocol, min_usd=min_usd, limit=50)
    tx_df = pd.DataFrame(tx.get("data", []))
    if not tx_df.empty:
        tx_df["usd_value"] = pd.to_numeric(tx_df["usd_value"], errors="coerce")
        st.dataframe(tx_df, use_container_width=True)
        st.caption("Rows are onchain flow events (Uniswap mint/burn or Ethena mint/burn-proxy transfers) with tx hash/block/time/USD.")
    else:
        st.info("No major transactions for filters.")
except Exception as e:
    st.warning(f"Could not load major transactions: {e}")

with st.expander("API/meta debug"):
    st.json({"flows_meta": flows.get("meta"), "api_url": api_url})
