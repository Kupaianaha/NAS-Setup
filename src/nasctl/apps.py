"""Discover the Docker Compose apps shipped in compose/."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

COMPOSE_FILE = "compose.yml"
# Compose ignores top-level keys starting with x-, so apps can carry nasctl metadata
METADATA_KEY = "x-nas"


@dataclass(frozen=True)
class App:
    """An app under compose/ and what the host must open for it."""

    name: str
    firewall_ports: tuple[int, ...] = ()


def discover_apps(compose_dir: Path) -> dict[str, App]:
    """Return every app in ``compose_dir``, keyed by directory name."""
    return {
        path.parent.name: _read_app(path) for path in sorted(compose_dir.glob(f"*/{COMPOSE_FILE}"))
    }


def _read_app(compose_file: Path) -> App:
    document = yaml.safe_load(compose_file.read_text(encoding="utf-8")) or {}
    metadata = document.get(METADATA_KEY) or {}
    ports = tuple(int(port) for port in metadata.get("firewall_ports", ()))
    return App(name=compose_file.parent.name, firewall_ports=ports)
