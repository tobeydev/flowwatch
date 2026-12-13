PROTOCOLS = {
    "uniswap_v3": {
        "label": "Uniswap V3 (selected Ethereum pools)",
        "chain": "ethereum",
        "entity_type": "pool",
        "source_tables": ["public.\"Uniswap_V3_mint\"", "public.\"Uniswap_V3_burn\"", "public.\"Uniswap_V3_pools_dim\"", "public.token_prices"],
    },
    "ethena_usde": {
        "label": "Ethena USDe (mint/burn proxy via Transfer zero-address)",
        "chain": "ethereum",
        "entity_type": "token",
        "source_tables": ["public.\"Ethena_usde_Transfer\"", "public.token_prices"],
    },
    "ethena_usdtb": {
        "label": "Ethena USDtb (mint/burn proxy via Transfer zero-address)",
        "chain": "ethereum",
        "entity_type": "token",
        "source_tables": ["public.\"Ethena_usdtb_Transfer\"", "public.token_prices"],
    },
}

# Selected pools tracked by the current FlowWatch indexer.
POOL_REGISTRY = [
    {"protocol": "uniswap_v3", "pool": "0x8ad599c3a0ff1de082011efddc58f1908eb6e6d8", "pair": "USDC/WETH", "fee_tier": "0.3%"},
    {"protocol": "uniswap_v3", "pool": "0x88e6a0c2ddd26feeb64f039a2c41296fcb3f5640", "pair": "USDC/WETH", "fee_tier": "0.05%"},
    {"protocol": "uniswap_v3", "pool": "0x4e68ccd3e89f51c3074ca5072bbac773960dfa36", "pair": "WETH/USDT", "fee_tier": "0.3%"},
    {"protocol": "uniswap_v3", "pool": "0x3416cf6c708da44db2624d63ea0aaef7113527c6", "pair": "USDC/USDT", "fee_tier": "0.01%"},
    {"protocol": "uniswap_v3", "pool": "0xbafead7c60ea473758ed6c6021505e8bbd7e8e5d", "pair": "AUSD/USDC", "fee_tier": "0.01%"},
]

# Canonical token metadata used by current FlowWatch extraction.
TOKEN_REGISTRY = [
    {"symbol": "WETH", "address": "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2", "decimals": 18},
    {"symbol": "AUSD", "address": "0x00000000efe302beaa2b3e6e1b18d08d69a9012a", "decimals": 6},
    {"symbol": "USDC", "address": "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48", "decimals": 6},
    {"symbol": "USDT", "address": "0xdac17f958d2ee523a2206206994597c13d831ec7", "decimals": 6},
    {"symbol": "USDe", "address": "0x4c9edd5852cd905f086c759e8383e09bff1e68b3", "decimals": 18},
    {"symbol": "USDtb", "address": "0xc139190f447e929f090edeb554d95abb8b18ac1c", "decimals": 18},
]

TOKEN_ALIASES = {
    "weth": "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2",
    "ausd": "0x00000000efe302beaa2b3e6e1b18d08d69a9012a",
    "usdc": "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
    "usdt": "0xdac17f958d2ee523a2206206994597c13d831ec7",
    "usde": "0x4c9edd5852cd905f086c759e8383e09bff1e68b3",
    "usdtb": "0xc139190f447e929f090edeb554d95abb8b18ac1c",
}
