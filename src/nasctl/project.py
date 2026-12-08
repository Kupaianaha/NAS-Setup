"""Locate the NAS-Setup checkout and the files nasctl reads and writes."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

CONFIG_NAME = "nas.toml"
EXAMPLE_CONFIG_NAME = "nas.example.toml"
SCHEMA_NAME = "nas.schema.json"


class ProjectNotFoundError(Exception):
    """Raised when no NAS-Setup checkout contains the working directory."""


@dataclass(frozen=True)
class Project:
    """Paths inside a NAS-Setup checkout."""

    root: Path

    @classmethod
    def find(cls, start: Path) -> Project:
        """Return the checkout containing ``start``, searching parent directories."""
        for candidate in (start, *start.parents):
            if (candidate / "ansible" / "site.yml").is_file():
                return cls(candidate)
        raise ProjectNotFoundError(f"no NAS-Setup checkout (ansible/site.yml) above {start}")

    @property
    def ansible_dir(self) -> Path:
        """Return the directory ansible-playbook runs from."""
        return self.root / "ansible"

    @property
    def compose_dir(self) -> Path:
        """Return the directory holding one folder per app."""
        return self.root / "compose"

    @property
    def inventory_path(self) -> Path:
        """Return where the generated inventory is written."""
        return self.ansible_dir / "generated" / "inventory.yml"

    @property
    def vault_path(self) -> Path:
        """Return the ansible-vault file holding secrets."""
        return self.ansible_dir / "group_vars" / "nas" / "vault.yml"

    @property
    def default_config(self) -> Path:
        """Return the default nas.toml location."""
        return self.root / CONFIG_NAME

    @property
    def example_config(self) -> Path:
        """Return the commented example config."""
        return self.root / EXAMPLE_CONFIG_NAME

    @property
    def schema_path(self) -> Path:
        """Return the JSON Schema used for editor autocomplete."""
        return self.root / SCHEMA_NAME
