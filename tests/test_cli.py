"""Command-line behavior, with Ansible itself stubbed out."""

from __future__ import annotations

import shutil
from collections.abc import Sequence
from pathlib import Path

import pytest

from nasctl import cli
from nasctl.cli import main, schema_text


@pytest.fixture
def checkout(repo_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Copy the parts of the repo nasctl reads into a temporary checkout and cd into it."""
    root = tmp_path / "NAS-Setup"
    shutil.copytree(
        repo_root / "ansible",
        root / "ansible",
        ignore=shutil.ignore_patterns("collections", ".ansible", "generated"),
    )
    shutil.copytree(repo_root / "compose", root / "compose")
    shutil.copy(repo_root / "nas.example.toml", root / "nas.example.toml")
    monkeypatch.chdir(root)
    return root


@pytest.fixture
def commands(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """Record commands instead of running Ansible."""
    recorded: list[list[str]] = []

    def fake_run(command: Sequence[str], *, cwd: Path) -> int:
        # ansible.cfg is only picked up when running from ansible/
        assert cwd.name == "ansible"
        recorded.append(list(command))
        return 0

    monkeypatch.setattr(cli, "run", fake_run)
    monkeypatch.setattr(cli, "ensure_collections", lambda project: 0)
    return recorded


def test_init_then_validate(checkout: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["init"]) == 0
    assert (checkout / "nas.toml").is_file()
    assert main(["init"]) == 1
    assert main(["validate"]) == 0
    assert "raidz2 pool 'tank' on 4 disk(s)" in capsys.readouterr().out


@pytest.mark.usefixtures("checkout")
def test_config_option_works_after_subcommand() -> None:
    assert main(["validate", "--config", "nas.example.toml"]) == 0
    assert main(["--config", "nas.example.toml", "validate"]) == 0


def test_validate_reports_errors(checkout: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (checkout / "nas.toml").write_text('[system]\nos = "windows"\n', encoding="utf-8")
    assert main(["validate"]) == 1
    assert "system.os" in capsys.readouterr().err


@pytest.mark.usefixtures("checkout")
def test_passthrough_rejected_for_validate() -> None:
    with pytest.raises(SystemExit):
        main(["-c", "nas.example.toml", "validate", "-K"])


def test_plan_runs_check_mode_with_passthrough(checkout: Path, commands: list[list[str]]) -> None:
    assert main(["-c", "nas.example.toml", "plan", "-K", "--tags", "samba"]) == 0
    (command,) = commands
    assert command[1:4] == ["site.yml", "-i", str(checkout / "ansible/generated/inventory.yml")]
    assert "--check" in command
    assert command[-3:] == ["-K", "--tags", "samba"]
    assert (checkout / "ansible/generated/inventory.yml").is_file()


def test_apply_local_writes_local_inventory(checkout: Path, commands: list[list[str]]) -> None:
    assert main(["-c", "nas.example.toml", "apply", "--local"]) == 0
    assert "--check" not in commands[0]
    inventory = (checkout / "ansible/generated/inventory.yml").read_text(encoding="utf-8")
    assert "ansible_connection: local" in inventory


def test_vault_prompt_added_only_when_vault_exists(
    checkout: Path, commands: list[list[str]]
) -> None:
    main(["-c", "nas.example.toml", "plan"])
    (checkout / "ansible/group_vars/nas").mkdir(parents=True, exist_ok=True)
    (checkout / "ansible/group_vars/nas/vault.yml").write_text("$ANSIBLE_VAULT;1.1;AES256\n")
    main(["-c", "nas.example.toml", "plan"])
    main(["-c", "nas.example.toml", "plan", "--vault-password-file=pw"])
    assert ["--ask-vault-pass" in command for command in commands] == [False, True, False]


def _enable_pool_creation(checkout: Path) -> None:
    text = (checkout / "nas.example.toml").read_text(encoding="utf-8")
    (checkout / "nas.toml").write_text(text.replace("create = false", "create = true"))


def test_create_pool_requires_opt_in(checkout: Path, commands: list[list[str]]) -> None:
    shutil.copy(checkout / "nas.example.toml", checkout / "nas.toml")
    assert main(["create-pool"]) == 1
    assert not commands


def test_create_pool_aborts_on_wrong_name(
    checkout: Path, commands: list[list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    _enable_pool_creation(checkout)
    monkeypatch.setattr("builtins.input", lambda prompt: "tnak")
    assert main(["create-pool"]) == 1
    assert not commands


def test_create_pool_passes_confirmation(
    checkout: Path, commands: list[list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    _enable_pool_creation(checkout)
    monkeypatch.setattr("builtins.input", lambda prompt: "tank")
    assert main(["create-pool", "-K"]) == 0
    (command,) = commands
    assert '{"storage_create_confirm": "tank"}' in command
    assert command[-3:] == ["--tags", "storage", "-K"]
    assert "--check" not in command


def test_schema_file_is_current(repo_root: Path) -> None:
    committed = (repo_root / "nas.schema.json").read_text(encoding="utf-8")
    assert committed == schema_text(), "run: nasctl schema --write"
