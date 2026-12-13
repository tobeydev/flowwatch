import fs from "node:fs/promises";
import path from "node:path";

const URL = "https://api.llama.fi/protocol/ethena";

function toDateUTC(sec) {
  return new Date(sec * 1000).toISOString().slice(0, 10); // yyyy-MM-dd
}

function csvEscape(value) {
  const s = String(value);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

async function main() {
  const res = await fetch(URL, {
    headers: { accept: "application/json", "user-agent": "flowwatch-ethena-tvl/1.0" },
  });
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new Error(`DefiLlama request failed (${res.status}): ${body.slice(0, 200)}`);
  }
  const json = await res.json();

  // Use total protocol TVL series (all chains) from DefiLlama.
  const points = Array.isArray(json.tvl) ? json.tvl : [];
  if (points.length === 0) {
    throw new Error("Unexpected DefiLlama response: missing tvl[]");
  }

  // Keep one row per UTC day (last value wins).
  const byDate = new Map();
  for (const p of points) {
    if (!p || typeof p.date !== "number" || typeof p.totalLiquidityUSD !== "number") continue;
    byDate.set(toDateUTC(p.date), p.totalLiquidityUSD);
  }

  const rows = [...byDate.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([date, tvl_usd]) => ({
      date,
      protocol: "Ethena",
      tvl_usd,
      source: "defillama:https://api.llama.fi/protocol/ethena",
    }));

  const outDir = path.resolve(process.cwd());
  const csvPath = path.join(outDir, "ethena_daily_tvl.csv");
  const jsonPath = path.join(outDir, "ethena_daily_tvl.json");

  const header = ["date", "protocol", "tvl_usd", "source"];
  const csv = [header.join(","), ...rows.map((r) => header.map((k) => csvEscape(r[k])).join(","))].join("\n") + "\n";
  await fs.writeFile(csvPath, csv, "utf8");
  await fs.writeFile(jsonPath, JSON.stringify(rows, null, 2) + "\n", "utf8");

  console.log(`Wrote ${rows.length} rows to ${csvPath}`);
  console.log(`Wrote ${rows.length} rows to ${jsonPath}`);
  console.log(`Range: ${rows[0]?.date} -> ${rows[rows.length - 1]?.date}`);
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
