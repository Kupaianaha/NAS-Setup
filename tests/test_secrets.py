"""Vault skeleton generation and plaintext cleanup."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml

from nasctl import secrets
from nasctl.config import NasConfig
from nasctl.runner import ansible_tool


def test_skeleton_lists_only_needed_secrets(raw_config: dict[str, Any]) -> None:
    skeleton = secrets.vault_skeleton(NasConfig.model_validate(raw_config))
    assert skeleton == {"vault_samba_passwords": {"nasuser": "change-me"}}


def test_skeleton_grows_with_features(raw_config: dict[str, Any]) -> None:
    raw_config["datasets"][0]["backup"] = True
    raw_config["backup"] = {"enabled": True, "repository": "s3:https://example.invalid/b"}
    raw_config["alerts"] = {"enabled": True}
    rendered = secrets.render_skeleton(NasConfig.model_validate(raw_config))
    parsed = yaml.safe_load(rendered)
    assert set(parsed) == {
        "vault_samba_passwords",
        "vault_restic_password",
        "vault_restic_env",
        "vault_ntfy_url",
    }


def test_plaintext_vault_removed_when_encrypt_fails(
    raw_config: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(secrets, "ansible_tool", lambda name: name)
    monkeypatch.setattr(secrets, "run", lambda command, cwd: 1)
    vault_path = tmp_path / "group_vars" / "nas" / "vault.yml"

    status = secrets.edit_vault(NasConfig.model_validate(raw_config), vault_path, tmp_path)

    assert status == 1
    assert not vault_path.exists()


def test_plaintext_vault_removed_when_interrupted(
    raw_config: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def interrupted(command: list[str], cwd: Path) -> int:
        raise KeyboardInterrupt

    monkeypatch.setattr(secrets, "ansible_tool", lambda name: name)
    monkeypatch.setattr(secrets, "run", interrupted)
    vault_path = tmp_path / "vault.yml"

    with pytest.raises(KeyboardInterrupt):
        secrets.edit_vault(NasConfig.model_validate(raw_config), vault_path, tmp_path)
    assert not vault_path.exists()


def test_real_ansible_vault_encrypts_skeleton(raw_config: dict[str, Any], tmp_path: Path) -> None:
    password_file = tmp_path / "pass"
    password_file.write_text("test-password\n", encoding="utf-8")
    vault_path = tmp_path / "vault.yml"
    vault_path.write_text(secrets.render_skeleton(NasConfig.model_validate(raw_config)))
    tool = ansible_tool("ansible-vault")

    subprocess.run(
        [tool, "encrypt", "--vault-password-file", str(password_file), str(vault_path)],
        check=True,
        capture_output=True,
    )

    assert secrets.is_encrypted(vault_path)
