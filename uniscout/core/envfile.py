"""Minimal .env loader (no extra dependency)."""
import os
from pathlib import Path

_LOADED = False


def load_env():
    global _LOADED
    if _LOADED:
        return
    _LOADED = True
    path = Path(__file__).resolve().parents[2] / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
