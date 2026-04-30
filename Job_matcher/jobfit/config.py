from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = ROOT_DIR / "config.yaml"


def load_config(config_path: str | None = None) -> dict[str, Any]:
    path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    with path.open("r", encoding="utf-8") as fh:
        config = yaml.safe_load(fh) or {}

    storage = config.setdefault("storage", {})
    root_dir_raw = Path(storage.get("root_dir", "~/.jobfit_strategist")).expanduser()
    if root_dir_raw.is_absolute():
        root_dir = root_dir_raw
    else:
        root_dir = (ROOT_DIR / root_dir_raw).resolve()
    storage["resolved_root_dir"] = str(root_dir)

    scoring = config.setdefault("scoring", {})
    weights = scoring.get("category_weights", {})
    weight_sum = sum(float(v) for v in weights.values()) if weights else 0.0
    if weights and abs(weight_sum - 1.0) > 0.001:
        raise ValueError(
            "Category weights in config.yaml must sum to 1.0. "
            f"Current sum: {weight_sum:.4f}"
        )

    return config
