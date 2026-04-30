import os
import sys
from pathlib import Path

from streamlit.web import cli as stcli


def load_local_env(env_path: Path) -> None:
    """Load simple KEY=VALUE pairs from .env into process environment."""
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.lower().startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue

        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        os.environ.setdefault(key, value)


def main() -> int:
    root = Path(__file__).resolve().parent
    app_target = root / "jobfit" / "ui" / "streamlit_app.py"
    load_local_env(root / ".env")

    os.environ.setdefault("STREAMLIT_BROWSER_GATHER_USAGE_STATS", "false")
    os.environ.setdefault("STREAMLIT_SERVER_FILE_WATCHER_TYPE", "auto")

    sys.argv = [
        "streamlit",
        "run",
        str(app_target),
        "--browser.gatherUsageStats=false",
    ]
    return stcli.main()


if __name__ == "__main__":
    raise SystemExit(main())
