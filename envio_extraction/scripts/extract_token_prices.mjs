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
const CACHE_FILE = path.resolve(process.cwd(), "token_prices.json");
const MAX_FILL_DAYS = 7;
const DAY_MS = 24 * 60 * 60 * 1000;

function toDateUTC(ms) {
  return new Date(ms).toISOString().slice(0, 10); // yyyy-MM-dd
}

function csvEscape(value) {
  const s = String(value);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

async function fetchTokenPrices(token, attempts = 6) {
  let lastError;
  for (let i = 0; i < attempts; i++) {
    try {
      const res = await fetch(token.url, {
        headers: { accept: "application/json", "user-agent": "flowwatch-token-prices/1.0" },
      });
      if (!res.ok) {
        const body = await res.text().catch(() => "");
        throw new Error(`CoinGecko request failed for ${token.symbol} (${res.status}): ${body.slice(0, 200)}`);
      }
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
    } catch (err) {
      // Retries also cover DNS/network failures (e.g. getaddrinfo EAI_AGAIN
      // while the host network is still coming up under WSL/systemd).
      lastError = err;
      if (i === attempts - 1) break;
      const waitMs = Math.min(30000, 5000 * 2 ** i);
      console.warn(
        `  ${token.symbol} fetch failed (${err.message}), retry ${i + 1}/${attempts - 1} in ${waitMs}ms...`
      );
      await sleep(waitMs);
    }
  }
  throw lastError ?? new Error(`Could not fetch prices for ${token.symbol}`);
}

async function cachedPrices() {
  try {
    const rows = JSON.parse(await fs.readFile(CACHE_FILE, "utf8"));
    return Array.isArray(rows) ? rows : [];
  } catch {
    return [];
  }
}

function fillToToday(rows) {
  if (rows.length === 0) return rows;
  const byDate = new Map(rows.map((r) => [r.date, r.price]));
  const dates = [...byDate.keys()].sort();
  const first = dates[0];
  const today = new Date().toISOString().slice(0, 10);
  let lastPrice = byDate.get(first);
  let filled = 0;
  for (
    let ts = Date.parse(`${first}T00:00:00Z`);
    ts < Date.parse(`${today}T00:00:00Z`);
    ts += DAY_MS
  ) {
    const date = toDateUTC(ts);
    if (!byDate.has(date)) {
      if (filled >= MAX_FILL_DAYS) {
        console.warn(`  ${rows[0].symbol}: more than ${MAX_FILL_DAYS} missing days; not filling past ${date}`);
        break;
      }
      byDate.set(date, lastPrice);
      filled += 1;
    }
    lastPrice = byDate.get(date);
  }
  if (filled > 0) {
    console.warn(
      `  ${rows[0].symbol}: forward-filled ${filled} day(s) with the last known price (no fresh quote available)`
    );
  }
  return [...byDate.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([date, price]) => ({ date, address: rows[0].address, symbol: rows[0].symbol, price }));
}

async function main() {
  const cache = await cachedPrices();
  const rows = [];
  for (const [idx, token] of TOKENS.entries()) {
    console.log(`Fetching ${token.symbol}...`);
    let tokenRows;
    try {
      tokenRows = await fetchTokenPrices(token);
    } catch (err) {
      // A transient DNS/API outage must not stop the whole refresh: fall back
      // to the last cached prices (forward-filled, with a warning).
      console.warn(`  ${token.symbol}: using cached prices (${err.message})`);
      tokenRows = cache.filter(
        (r) => r.symbol === token.symbol && r.address === token.address
      );
      if (tokenRows.length === 0) {
        throw new Error(`No cached prices for ${token.symbol}; cannot continue`);
      }
    }
    tokenRows = fillToToday(tokenRows);
    console.log(`  ${tokenRows.length} rows (through ${tokenRows.at(-1).date})`);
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
