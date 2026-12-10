"""Tests for the saved config file."""

import json
from unittest.mock import patch

import pytest

from zhuk.config import ConfigError, load_config, save_config


def test_missing_file_loads_as_empty(tmp_path):
    assert load_config(tmp_path / "missing.json") == {}


def test_save_creates_private_file(tmp_path):
    path = tmp_path / "zhuk" / "config.json"

    save_config({"client_id": "new-id", "redirect_uri": None}, path)

    assert json.loads(path.read_text()) == {"client_id": "new-id"}
    assert path.stat().st_mode & 0o777 == 0o600


def test_save_keeps_other_keys(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"client_id": "saved-id", "redirect_uri": "saved-uri", "other": 1}))

    save_config({"client_id": "new-id"}, path)

    assert json.loads(path.read_text()) == {"client_id": "new-id", "redirect_uri": "saved-uri", "other": 1}


def test_blank_values_are_never_saved(tmp_path):
    path = tmp_path / "config.json"

    save_config({"client_id": "  ", "redirect_uri": ""}, path)

    assert not path.exists()


def test_blank_and_non_string_saved_values_are_ignored(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"client_id": "saved-id", "redirect_uri": "  ", "other": 5}))

    assert load_config(path) == {"client_id": "saved-id"}


def test_unchanged_values_do_not_rewrite_file(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"client_id": "saved-id"}))

    with patch("zhuk.config.os.open") as open_file:
        save_config({"client_id": "saved-id"}, path)

    open_file.assert_not_called()


def test_invalid_json_raises_and_is_not_overwritten(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{broken")

    with pytest.raises(ConfigError, match="Invalid JSON"):
        save_config({"client_id": "new-id"}, path)

    assert path.read_text() == "{broken"


def test_non_object_root_raises(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(["client_id"]))

    with pytest.raises(ConfigError, match="must contain a JSON object"):
        save_config({"client_id": "new-id"}, path)


def test_failed_write_raises(tmp_path):
    with patch("zhuk.config.os.open", side_effect=OSError("read-only")):
        with pytest.raises(ConfigError, match="Cannot write config file"):
            save_config({"client_id": "new-id"}, tmp_path / "config.json")
