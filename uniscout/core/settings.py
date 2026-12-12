"""Shared configuration loader for the agentic layer."""
from pathlib import Path
import os
import yaml

from uniscout.core.envfile import load_env


def load_agentic_settings(path="config/agentic.yaml"):
    load_env()
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"Missing configuration file: {config_path}")
    with config_path.open("r", encoding="utf-8") as handle:
        settings = yaml.safe_load(handle) or {}
    obscura_url = os.getenv("OBSCURA_CDP_URL")
    if obscura_url:
        settings.setdefault("browser", {})["cdp_url"] = obscura_url
    return settings