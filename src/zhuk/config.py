"""Saved Spotify settings in ~/.config/zhuk/config.json."""

import json
import os
from pathlib import Path

FIELDS = ("client_id", "redirect_uri")


class ConfigError(Exception):
    """The config file cannot be read or written."""


def config_path() -> Path:
    config_home = os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"
    return Path(config_home) / "zhuk" / "config.json"


def read_file(path: Path) -> dict:
    """Return the JSON object in the file, or an empty dict if there is no file."""
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ConfigError(f"Invalid JSON in config file {path}: {exc}.") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"Config file {path} must contain a JSON object.")
    return data


def load_config(path: Path | None = None) -> dict[str, str]:
    """Return the saved settings that are non-blank strings."""
    data = read_file(path or config_path())
    return {key: data[key].strip() for key in FIELDS if isinstance(data.get(key), str) and data[key].strip()}


def save_config(values: dict[str, str | None], path: Path | None = None) -> None:
    """Write the non-blank values into the file, keeping its other keys."""
    updates = {key: value.strip() for key, value in values.items() if value and value.strip()}
    if not updates:
        return

    path = path or config_path()
    data = read_file(path)  # raises rather than overwriting a file it cannot parse
    if all(data.get(key) == value for key, value in updates.items()):
        return

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data | updates, handle, indent=2)
    except OSError as exc:
        raise ConfigError(f"Cannot write config file {path}: {exc}.") from exc
