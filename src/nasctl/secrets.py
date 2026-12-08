"""Work out which vault entries a config needs and manage the encrypted vault file."""

from __future__ import annotations

from pathlib import Path

import yaml

from nasctl.config import NasConfig
from nasctl.runner import ansible_tool, run

PLACEHOLDER = "change-me"
VAULT_MARKER = "$ANSIBLE_VAULT"
SKELETON_HEADER = (
    "# Secrets for nas.toml. Replace every change-me, save, and close the editor.\n"
    "# Keep vault_restic_password somewhere outside the NAS too: backups cannot be\n"
    "# restored without it.\n"
)


def vault_skeleton(config: NasConfig) -> dict[str, object]:
    """Return the vault entries ``config`` needs, filled with placeholders."""
    skeleton: dict[str, object] = {}
    if config.users:
        skeleton["vault_samba_passwords"] = {user.name: PLACEHOLDER for user in config.users}
    if config.backup.enabled:
        skeleton["vault_restic_password"] = PLACEHOLDER
        skeleton["vault_restic_env"] = {
            "AWS_ACCESS_KEY_ID": PLACEHOLDER,
            "AWS_SECRET_ACCESS_KEY": PLACEHOLDER,
        }
    if config.alerts.enabled:
        skeleton["vault_ntfy_url"] = "https://ntfy.sh/replace-with-a-long-random-topic"
    return skeleton


def render_skeleton(config: NasConfig) -> str:
    """Return the skeleton as commented YAML."""
    body = yaml.safe_dump(vault_skeleton(config), sort_keys=False, default_flow_style=False)
    return SKELETON_HEADER + "---\n" + body


def is_encrypted(path: Path) -> bool:
    """Return whether ``path`` is an ansible-vault encrypted file."""
    with path.open(encoding="utf-8") as handle:
        return handle.readline().startswith(VAULT_MARKER)


def edit_vault(config: NasConfig, vault_path: Path, ansible_dir: Path) -> int:
    """Open the vault in an editor, creating it from the skeleton first if missing."""
    vault = ansible_tool("ansible-vault")
    if vault_path.exists():
        return run([vault, "edit", str(vault_path)], cwd=ansible_dir)
    vault_path.parent.mkdir(parents=True, exist_ok=True)
    vault_path.write_text(render_skeleton(config), encoding="utf-8")
    try:
        status = run([vault, "encrypt", str(vault_path)], cwd=ansible_dir)
    finally:
        # Never leave a plaintext vault behind, even with placeholder values
        if not is_encrypted(vault_path):
            vault_path.unlink()
    if status != 0:
        return status
    return run([vault, "edit", str(vault_path)], cwd=ansible_dir)
