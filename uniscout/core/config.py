
"""Centralised configuration loading for UniScout AI."""

from pathlib import Path
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"


def load_yaml(path: Path | str, default=None):
    """Load a YAML file, returning default when absent or empty."""
    file_path = Path(path)

    if not file_path.is_absolute():
        file_path = PROJECT_ROOT / file_path

    if not file_path.exists():
        return {} if default is None else default

    with file_path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or (
            {} if default is None else default
        )


def load_profile():
    return load_yaml(CONFIG_DIR / "profile.yaml", {})


def load_sources():
    return load_yaml(CONFIG_DIR / "sources.yaml", {})
