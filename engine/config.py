"""Configuration loader and shared path constants."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
CONFIG_PATH = DATA_DIR / "config.json"


def load_config(path: Path | None = None) -> dict[str, Any]:
    """Load and return the project JSON configuration."""
    target = path or CONFIG_PATH
    with target.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def get_universe_map(config: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
    """Return universe metadata keyed by normalized lowercase symbol (e.g. 'sh512480')."""
    cfg = config or load_config()
    return {item["symbol"].lower(): item for item in cfg.get("universe", [])}


def get_all_symbols(config: dict[str, Any] | None = None) -> list[str]:
    """Return all tracked symbols in configured order."""
    cfg = config or load_config()
    return [item["symbol"].lower() for item in cfg.get("universe", [])]
