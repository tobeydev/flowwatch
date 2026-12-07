"""Shared config loading for FlowWatch."""
import os
from pathlib import Path

import yaml
from dotenv import load_dotenv
from web3 import Web3

load_dotenv()

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "protocols.yaml"


def load_config() -> dict:
    cfg = yaml.safe_load(CONFIG_PATH.read_text())
    cfg["token"]["address"] = Web3.to_checksum_address(cfg["token"]["address"])
    for proto in cfg["protocols"]:
        for item in proto["holding_addresses"]:
            item["address"] = Web3.to_checksum_address(item["address"])
    return cfg


def require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"{name} is not set in .env")
    return value