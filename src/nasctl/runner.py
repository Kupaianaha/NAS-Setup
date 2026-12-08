"""Run Ansible command-line tools from the nasctl environment."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path

import yaml

from nasctl.project import Project

VAULT_PASSWORD_ENV = "ANSIBLE_VAULT_PASSWORD_FILE"
VAULT_FLAGS = (
    "--ask-vault-pass",
    "--ask-vault-password",
    "-J",
    "--vault-password-file",
    "--vault-id",
)
COLLECTIONS_DIR = "collections"


class ToolNotFoundError(Exception):
    """Raised when an Ansible command-line tool is not installed."""


def ansible_tool(name: str) -> str:
    """Return the path to an Ansible tool, preferring the one installed next to nasctl."""
    beside_python = shutil.which(name, path=str(Path(sys.executable).parent))
    found = beside_python or shutil.which(name)
    if found is None:
        raise ToolNotFoundError(f"{name} not found; install with: pip install -e .")
    return found


def run(command: Sequence[str], *, cwd: Path) -> int:
    """Run ``command`` attached to the terminal and return its exit status."""
    return subprocess.run(list(command), cwd=cwd, check=False).returncode


def ensure_collections(project: Project) -> int:
    """Install the Ansible collections from requirements.yml if any are missing."""
    requirements = project.ansible_dir / "requirements.yml"
    document = yaml.safe_load(requirements.read_text(encoding="utf-8"))
    installed = project.ansible_dir / COLLECTIONS_DIR / "ansible_collections"
    missing = [
        entry["name"]
        for entry in document["collections"]
        if not (installed / Path(*entry["name"].split("."))).is_dir()
    ]
    if not missing:
        return 0
    print(f"Installing Ansible collections: {', '.join(missing)}")
    command = [ansible_tool("ansible-galaxy"), "collection", "install", "-r", str(requirements)]
    return run([*command, "-p", COLLECTIONS_DIR], cwd=project.ansible_dir)


def playbook_command(
    project: Project,
    *,
    check: bool,
    extra_vars: Mapping[str, object] | None = None,
    passthrough: Sequence[str] = (),
) -> list[str]:
    """Build the ansible-playbook command line for site.yml."""
    command = [ansible_tool("ansible-playbook"), "site.yml", "-i", str(project.inventory_path)]
    if check:
        command += ["--check", "--diff"]
    if _needs_vault_prompt(project, passthrough):
        command.append("--ask-vault-pass")
    if extra_vars:
        command += ["--extra-vars", json.dumps(dict(extra_vars))]
    return [*command, *passthrough]


def _needs_vault_prompt(project: Project, passthrough: Sequence[str]) -> bool:
    if not project.vault_path.exists() or os.environ.get(VAULT_PASSWORD_ENV):
        return False
    return not any(arg.split("=", 1)[0] in VAULT_FLAGS for arg in passthrough)
