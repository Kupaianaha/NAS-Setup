"""Shared fixtures for nasctl tests."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent

MINIMAL_CONFIG: dict[str, Any] = {
    "system": {
        "hostname": "nas01",
        "address": "nas.local",
        "admin_user": "admin",
        "os": "ubuntu-26.04",
        "lan_cidr": "192.168.1.0/24",
    },
    "storage": {
        "layout": "mirror",
        "disks": ["/dev/disk/by-id/ata-A", "/dev/disk/by-id/ata-B"],
    },
    "datasets": [{"name": "documents", "share": {"users": ["nasuser"]}}],
    "users": [{"name": "nasuser"}],
}


@pytest.fixture
def raw_config() -> dict[str, Any]:
    """Return a fresh, valid config dictionary that tests may modify."""
    return copy.deepcopy(MINIMAL_CONFIG)


@pytest.fixture
def repo_root() -> Path:
    """Return the repository root."""
    return REPO_ROOT
