"""Load the single versioned config."""
from functools import lru_cache
from pathlib import Path
import os
import yaml

ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


_load_dotenv()


@lru_cache
def load() -> dict:
    path = Path(os.environ.get("ANALYST_DESK_CONFIG", ROOT / "config" / "config.yaml"))
    return yaml.safe_load(path.read_text())
