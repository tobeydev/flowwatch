import fs from "node:fs/promises";
import path from "node:path";

const TOKENS = [
  {
    symbol: "WETH",
    address: "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
    url: "https://api.coingecko.com/api/v3/coins/weth/market_chart?vs_currency=usd&days=365&interval=daily",
  },
  {
    symbol: "AUSD",
    address: "0x00000000efe302beaa2b3e6e1b18d08d69a9012a",
    url: "https://api.coingecko.com/api/v3/coins/agora-dollar/market_chart?vs_currency=usd&days=365&interval=daily",
  },
  {
    symbol: "USDC",
    address: "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
    url: "https://api.coingecko.com/api/v3/coins/usd-coin/market_chart?vs_currency=usd&days=365&interval=daily",
  },
  {
    symbol: "USDT",
    address: "0xdac17f958d2ee523a2206206994597c13d831ec7",
    url: "https://api.coingecko.com/api/v3/coins/tether/market_chart?vs_currency=usd&days=365&interval=daily",
  },
  {
    symbol: "USDe",
    address: "0x4c9edd5852cd905f086c759e8383e09bff1e68b3",
    url: "https://api.coingecko.com/api/v3/coins/ethena-usde/market_chart?vs_currency=usd&days=365&interval=daily",
  },
  {
    symbol: "USDTb",
    address: "0xc139190f447e929f090edeb554d95abb8b18ac1c",
    url: "https://api.coingecko.com/api/v3/coins/usdtb/market_chart?vs_currency=usd&days=365&interval=daily",
  },
];

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function toDateUTC(ms) {
  return new Date(ms).toISOString().slice(0, 10); // yyyy-MM-dd
}

function csvEscape(value) {
  const s = String(value);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

async function fetchTokenPrices(token, attempts = 5) {
  for (let i = 0; i < attempts; i++) {
    const res = await fetch(token.url, {
      headers: { accept: "application/json", "user-agent": "flowwatch-token-prices/1.0" },
    });
    if (res.ok) {
      const json = await res.json();
      if (!Array.isArray(json.prices)) {
        throw new Error(`Unexpected response for ${token.symbol}: missing prices[]`);
      }

      // Keep one row per UTC day (last value wins) to make the table stable.
      const byDate = new Map();
      for (const entry of json.prices) {
        if (!Array.isArray(entry) || entry.length < 2) continue;
        const [tsMs, price] = entry;
        if (typeof tsMs !== "number" || typeof price !== "number") continue;
        byDate.set(toDateUTC(tsMs), price);
      }

      return [...byDate.entries()]
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([date, price]) => ({
          date,
          address: token.address,
          symbol: token.symbol,
          price,
        }));
    }

    const body = await res.text().catch(() => "");
    const retryable = res.status === 429 || res.status >= 500;
    if (!retryable || i === attempts - 1) {
      throw new Error(`CoinGecko request failed for ${token.symbol} (${res.status}): ${body.slice(0, 200)}`);
    }
    const waitMs = Math.min(30000, 5000 * 2 ** i);
    console.warn(`  ${token.symbol} rate-limited/error ${res.status}, retrying in ${waitMs}ms...`);
    await sleep(waitMs);
  }
  throw new Error(`unreachable`);
}

async function main() {
  const rows = [];
  for (const [idx, token] of TOKENS.entries()) {
    console.log(`Fetching ${token.symbol}...`);
    const tokenRows = await fetchTokenPrices(token);
    console.log(`  ${tokenRows.length} rows`);
    rows.push(...tokenRows);
    if (idx < TOKENS.length - 1) await sleep(12000); // gentle pacing for CoinGecko free tier
  }

  rows.sort((a, b) => a.date.localeCompare(b.date) || a.symbol.localeCompare(b.symbol));

  const outDir = path.resolve(process.cwd());
  const csvPath = path.join(outDir, "token_prices.csv");
  const jsonPath = path.join(outDir, "token_prices.json");

  const header = ["date", "address", "symbol", "price"];
  const csv = [header.join(","), ...rows.map((r) => header.map((k) => csvEscape(r[k])).join(","))].join("\n") + "\n";
  await fs.writeFile(csvPath, csv, "utf8");
  await fs.writeFile(jsonPath, JSON.stringify(rows, null, 2) + "\n", "utf8");

  console.log(`Wrote ${rows.length} rows to ${csvPath}`);
  console.log(`Wrote ${rows.length} rows to ${jsonPath}`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
