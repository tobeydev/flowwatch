# FlowWatch Demo Script (MCP + UI)

## Preconditions
1. Envio/Postgres running and indexed tables present.
2. Manual analytics bootstrapped:
   ```bash
   cd /home/tobey/flowwatch/envio_extraction
   ./scripts/bootstrap_db.sh
   ```
3. API running (`http://localhost:8000`).
4. MCP client connected to `04_mcp_server` (stdio).

## MCP demo (required)
Paste this prompt into an MCP-capable client connected to FlowWatch:

> Which DeFi protocols experienced the largest USDC capital outflows over the last seven days? Identify the major transactions responsible and compare them with their previous 30-day activity.
> Use FlowWatch MCP tools only. Be explicit about dataset scope. Include tx hashes/dates and the computed 7d vs previous-30d numbers.

Expected tool usage (good evidence in transcript/logs):
- `get_usdc_capital_flows` (`days=7`, `compare_previous_days=30`)
- `get_usdc_outflow_transactions` (`days=7`)
- optionally `compare_protocol_tvl` (to explicitly separate TVL from flows)

What the answer should include:
- Scope statement (tracked Uniswap V3 USDC pools on Ethereum; Ethena USDe/USDtb tracked separately)
- 7d window and previous 30d window (data-relative dates)
- Per-pool 7d outflow/inflow/net and previous-30d comparison
- Top tx hashes with date/block/amount/USD
- Caveat: Burn liquidity outflow != all USDC transfers; TVL != net flow

## UI demo (optional but quick)
```bash
cd /home/tobey/flowwatch
./scripts/run_local.sh
```
Open `http://localhost:8501` and show:
- flows chart
- largest outflows table
- TVL comparison chart
- unusual movements
- major transactions table
