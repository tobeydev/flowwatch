import { indexer } from "envio";

const POOLS: Array<{
  pool: string;
  token0: string;
  symbol0: string;
  decimals_token0: number;
  token1: string;
  symbol1: string;
  decimals_token1: number;
}> = [
  {
    pool: "0xbafead7c60ea473758ed6c6021505e8bbd7e8e5d",
    token0: "0x00000000efe302beaa2b3e6e1b18d08d69a9012a",
    symbol0: "AUSD",
    decimals_token0: 6,
    token1: "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
    symbol1: "USDC",
    decimals_token1: 6,
  },
  {
    pool: "0x8ad599c3a0ff1de082011efddc58f1908eb6e6d8",
    token0: "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
    symbol0: "USDC",
    decimals_token0: 6,
    token1: "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
    symbol1: "WETH",
    decimals_token1: 18,
  },
  {
    pool: "0x3416cf6c708da44db2624d63ea0aaef7113527c6",
    token0: "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
    symbol0: "USDC",
    decimals_token0: 6,
    token1: "0xdac17f958d2ee523a2206206994597c13d831ec7",
    symbol1: "USDT",
    decimals_token1: 6,
  },
  {
    pool: "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640",
    token0: "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
    symbol0: "USDC",
    decimals_token0: 6,
    token1: "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
    symbol1: "WETH",
    decimals_token1: 18,
  },
  {
    pool: "0x4e68ccd3e89f51c3074ca5072bbac773960dfa36",
    token0: "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
    symbol0: "WETH",
    decimals_token0: 18,
    token1: "0xdac17f958d2ee523a2206206994597c13d831ec7",
    symbol1: "USDT",
    decimals_token1: 6,
  },
];

const POOLS_BY_ID = new Map(POOLS.map((p) => [p.pool.toLowerCase(), p]));

async function ensurePoolDim(
  context: { Uniswap_V3_pools_dim: { get: (id: string) => Promise<any>; set: (entity: any) => void } },
  poolAddress: string,
) {
  const key = poolAddress.toLowerCase();
  const existing = await context.Uniswap_V3_pools_dim.get(key);
  if (existing) return;

  const meta = POOLS_BY_ID.get(key);
  context.Uniswap_V3_pools_dim.set({
    id: key,
    pool: key,
    token0: meta?.token0 ?? "",
    symbol0: meta?.symbol0 ?? "",
    decimals_token0: meta?.decimals_token0 ?? 0,
    token1: meta?.token1 ?? "",
    symbol1: meta?.symbol1 ?? "",
    decimals_token1: meta?.decimals_token1 ?? 0,
  });
}

indexer.onEvent(
  { contract: "UniswapV3Pool", event: "Mint" },
  async ({ event, context }) => {
    const pool = event.srcAddress.toLowerCase();
    await ensurePoolDim(context as any, pool);

    context.Uniswap_V3_mint.set({
      id: `${event.chainId}-${event.block.number}-${event.logIndex}`,
      chainId: event.chainId,
      blockNumber: event.block.number,
      blockTimestamp: event.block.timestamp,
      txHash: event.transaction.hash,
      logIndex: event.logIndex,
      pool,
      sender: event.params.sender,
      owner: event.params.owner,
      tickLower: event.params.tickLower,
      tickUpper: event.params.tickUpper,
      amount: event.params.amount,
      amount0: event.params.amount0,
      amount1: event.params.amount1,
    });
  },
);

indexer.onEvent(
  { contract: "UniswapV3Pool", event: "Burn" },
  async ({ event, context }) => {
    const pool = event.srcAddress.toLowerCase();
    await ensurePoolDim(context as any, pool);

    context.Uniswap_V3_burn.set({
      id: `${event.chainId}-${event.block.number}-${event.logIndex}`,
      chainId: event.chainId,
      blockNumber: event.block.number,
      blockTimestamp: event.block.timestamp,
      txHash: event.transaction.hash,
      logIndex: event.logIndex,
      pool,
      owner: event.params.owner,
      tickLower: event.params.tickLower,
      tickUpper: event.params.tickUpper,
      amount: event.params.amount,
      amount0: event.params.amount0,
      amount1: event.params.amount1,
    });
  },
);

indexer.onEvent(
  { contract: "EthenaUSDe", event: "Transfer" },
  async ({ event, context }) => {
    context.Ethena_usde_Transfer.set({
      id: `${event.chainId}-${event.block.number}-${event.logIndex}`,
      chainId: event.chainId,
      blockNumber: event.block.number,
      blockTimestamp: event.block.timestamp,
      txHash: event.transaction.hash,
      logIndex: event.logIndex,
      token: event.srcAddress.toLowerCase(),
      from: event.params.from,
      to: event.params.to,
      value: event.params.value,
    });
  },
);

indexer.onEvent(
  { contract: "EthenaUSDTb", event: "Transfer" },
  async ({ event, context }) => {
    context.Ethena_usdtb_Transfer.set({
      id: `${event.chainId}-${event.block.number}-${event.logIndex}`,
      chainId: event.chainId,
      blockNumber: event.block.number,
      blockTimestamp: event.block.timestamp,
      txHash: event.transaction.hash,
      logIndex: event.logIndex,
      token: event.srcAddress.toLowerCase(),
      from: event.params.from,
      to: event.params.to,
      value: event.params.value,
    });
  },
);
