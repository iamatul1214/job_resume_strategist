from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def append_request_log(
    config: dict[str, Any],
    component: str,
    destination: str,
    mode: str,
) -> None:
    storage_cfg = config.get("storage", {})
    root = Path(storage_cfg.get("resolved_root_dir", "~/.jobfit_strategist")).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    log_path = root / "request_log.jsonl"

    event = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "component": component,
        "destination": destination,
        "mode": mode,
    }
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(event, ensure_ascii=True) + "\n")
