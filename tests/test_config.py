"""Validation rules for nas.toml."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from nasctl.config import ConfigError, NasConfig, load_config


def _errors(raw: dict[str, Any]) -> str:
    with pytest.raises(ValidationError) as caught:
        NasConfig.model_validate(raw)
    return str(caught.value)


def test_minimal_config_is_valid(raw_config: dict[str, Any]) -> None:
    config = NasConfig.model_validate(raw_config)
    assert config.storage.pool == "tank"
    assert config.system.os.version == "26.04"
    assert not config.storage.create


def test_example_config_is_valid(repo_root: Path) -> None:
    config = load_config(repo_root / "nas.example.toml")
    assert config.storage.layout.value == "raidz2"


def test_unknown_key_is_rejected(raw_config: dict[str, Any]) -> None:
    raw_config["system"]["hostnmae"] = "typo"
    assert "hostnmae" in _errors(raw_config)


def test_unsupported_os_is_rejected(raw_config: dict[str, Any]) -> None:
    raw_config["system"]["os"] = "ubuntu-22.04"
    assert "ubuntu-26.04" in _errors(raw_config)


def test_unknown_timezone_is_rejected(raw_config: dict[str, Any]) -> None:
    raw_config["system"]["timezone"] = "Mars/Olympus"
    assert "unknown timezone" in _errors(raw_config)


@pytest.mark.parametrize(
    ("layout", "disk_count"),
    [("mirror", 1), ("raidz1", 2), ("raidz2", 3), ("raidz3", 4)],
)
def test_layout_needs_enough_disks(
    raw_config: dict[str, Any], layout: str, disk_count: int
) -> None:
    raw_config["storage"] = {
        "layout": layout,
        "disks": [f"/dev/disk/by-id/ata-{n}" for n in range(disk_count)],
    }
    assert f"needs at least {disk_count + 1} disks" in _errors(raw_config)


def test_unstable_disk_path_is_rejected(raw_config: dict[str, Any]) -> None:
    raw_config["storage"]["disks"] = ["/dev/sda", "/dev/disk/by-id/ata-B"]
    assert "/dev/sda" in _errors(raw_config)


def test_duplicate_disk_is_rejected(raw_config: dict[str, Any]) -> None:
    raw_config["storage"]["disks"] = ["/dev/disk/by-id/ata-A"] * 2
    assert "more than once" in _errors(raw_config)


def test_unsupported_backend_is_rejected(raw_config: dict[str, Any]) -> None:
    raw_config["storage"]["backend"] = "btrfs"
    assert "zfs" in _errors(raw_config)


def test_share_user_must_exist(raw_config: dict[str, Any]) -> None:
    raw_config["users"] = []
    assert "unknown user 'nasuser'" in _errors(raw_config)


def test_duplicate_dataset_is_rejected(raw_config: dict[str, Any]) -> None:
    raw_config["datasets"].append({"name": "documents"})
    assert "dataset 'documents' is defined more than once" in _errors(raw_config)


def test_backup_flag_requires_backup_section(raw_config: dict[str, Any]) -> None:
    raw_config["datasets"][0]["backup"] = True
    assert "[backup] is not enabled" in _errors(raw_config)


def test_enabled_backup_requires_a_dataset(raw_config: dict[str, Any]) -> None:
    raw_config["backup"] = {"enabled": True, "repository": "s3:https://example.invalid/b"}
    assert "no dataset sets backup = true" in _errors(raw_config)


def test_enabled_backup_requires_repository(raw_config: dict[str, Any]) -> None:
    raw_config["backup"] = {"enabled": True}
    raw_config["datasets"][0]["backup"] = True
    assert "repository is required" in _errors(raw_config)


def test_apps_require_appdata_dataset(raw_config: dict[str, Any]) -> None:
    raw_config["apps"] = {"enabled": ["netdata"]}
    assert "dataset named 'appdata'" in _errors(raw_config)


def test_load_config_reports_every_problem(tmp_path: Path) -> None:
    path = tmp_path / "nas.toml"
    path.write_text('[system]\nhostname = "Bad Name"\n', encoding="utf-8")
    with pytest.raises(ConfigError) as caught:
        load_config(path)
    message = str(caught.value)
    assert "system.hostname" in message
    assert "storage: Field required" in message


def test_load_config_reports_bad_toml(tmp_path: Path) -> None:
    path = tmp_path / "nas.toml"
    path.write_text("[system\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="not valid TOML"):
        load_config(path)


def test_load_config_reports_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="nasctl init"):
        load_config(tmp_path / "nas.toml")
