"""Schema for nas.toml, the single file that describes the NAS."""

from __future__ import annotations

import tomllib
import zoneinfo
from collections import Counter
from enum import StrEnum
from ipaddress import IPv4Network
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

USER_NAME_PATTERN = r"^[a-z_][a-z0-9_-]{0,31}$"
HOSTNAME_PATTERN = r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$"
ZFS_NAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,254}$"
STABLE_DISK_PREFIX = "/dev/disk/by-id/"


class ConfigError(Exception):
    """Raised when nas.toml cannot be read or does not describe a valid NAS."""


class StrictModel(BaseModel):
    """Base for config sections: immutable, and unknown keys are errors so typos surface."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class OperatingSystem(StrEnum):
    """Server releases the playbook supports."""

    UBUNTU_2404 = "ubuntu-24.04"
    UBUNTU_2604 = "ubuntu-26.04"

    @property
    def distribution(self) -> str:
        """Return the distribution name as Ansible facts report it."""
        return "Ubuntu"

    @property
    def version(self) -> str:
        """Return the release version as Ansible facts report it."""
        return self.value.split("-", maxsplit=1)[1]


class SystemConfig(StrictModel):
    """Host identity, access and network."""

    hostname: str = Field(pattern=HOSTNAME_PATTERN)
    address: str = Field(min_length=1, description="Name or IP used to reach the NAS over SSH")
    admin_user: str = Field(pattern=USER_NAME_PATTERN)
    os: OperatingSystem
    timezone: str = "UTC"
    lan_cidr: IPv4Network
    ssh_password_auth: bool = False

    @field_validator("timezone")
    @classmethod
    def _known_timezone(cls, value: str) -> str:
        try:
            zoneinfo.ZoneInfo(value)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError) as error:
            raise ValueError(f"unknown timezone {value!r}") from error
        return value


class ZfsLayout(StrEnum):
    """How the pool's disks are combined."""

    SINGLE = "single"
    MIRROR = "mirror"
    RAIDZ1 = "raidz1"
    RAIDZ2 = "raidz2"
    RAIDZ3 = "raidz3"

    @property
    def min_disks(self) -> int:
        """Return the fewest disks that make this layout worthwhile."""
        return {"single": 1, "mirror": 2, "raidz1": 3, "raidz2": 4, "raidz3": 5}[self.value]


class ZfsStorage(StrictModel):
    """A ZFS pool built from whole disks."""

    backend: Literal["zfs"] = "zfs"
    pool: str = Field(default="tank", pattern=ZFS_NAME_PATTERN)
    layout: ZfsLayout
    disks: tuple[str, ...] = Field(min_length=1)
    create: bool = Field(default=False, description="Allow nasctl create-pool to build the pool")
    ashift: int = Field(default=12, ge=9, le=16)

    @field_validator("disks")
    @classmethod
    def _stable_unique_disks(cls, disks: tuple[str, ...]) -> tuple[str, ...]:
        unstable = [disk for disk in disks if not disk.startswith(STABLE_DISK_PREFIX)]
        if unstable:
            raise ValueError(
                f"use {STABLE_DISK_PREFIX} paths, which survive reboots: {', '.join(unstable)}"
            )
        if len(set(disks)) != len(disks):
            raise ValueError("a disk is listed more than once")
        return disks

    @model_validator(mode="after")
    def _enough_disks(self) -> Self:
        if len(self.disks) < self.layout.min_disks:
            raise ValueError(
                f"{self.layout.value} needs at least {self.layout.min_disks} disks, "
                f"got {len(self.disks)}"
            )
        return self


# Becomes Annotated[ZfsStorage | OtherStorage, Field(discriminator="backend")]
# once a second backend exists; nas.toml files stay valid because they already name it
type StorageConfig = ZfsStorage


class ShareConfig(StrictModel):
    """Samba share settings for a dataset."""

    users: tuple[str, ...] = Field(min_length=1)
    read_only: bool = False
    comment: str | None = None


class DatasetConfig(StrictModel):
    """One dataset: where it lives, whether it is snapshotted, shared and backed up."""

    name: str = Field(pattern=ZFS_NAME_PATTERN)
    snapshots: bool = True
    backup: bool = False
    share: ShareConfig | None = None
    properties: dict[str, str] = Field(default_factory=dict)


class UserConfig(StrictModel):
    """A file-sharing account; its password lives in the vault."""

    name: str = Field(pattern=USER_NAME_PATTERN)


class AppsConfig(StrictModel):
    """Docker Compose stacks to run."""

    enabled: tuple[str, ...] = ()
    appdata_dataset: str = "appdata"


class RetentionConfig(StrictModel):
    """How many restic snapshots to keep per period."""

    daily: int = Field(default=7, ge=0)
    weekly: int = Field(default=4, ge=0)
    monthly: int = Field(default=12, ge=0)


class BackupConfig(StrictModel):
    """Offsite restic backups."""

    enabled: bool = False
    repository: str = ""
    schedule: str = "*-*-* 03:30"
    check_schedule: str = "Sun *-*-* 05:00"
    check_subset: str = Field(default="5%", pattern=r"^\d{1,3}%$")
    upload_limit_kib: int = Field(default=0, ge=0)
    healthcheck_url: str = ""
    retention: RetentionConfig = RetentionConfig()

    @model_validator(mode="after")
    def _repository_when_enabled(self) -> Self:
        if self.enabled and not self.repository:
            raise ValueError("repository is required when backups are enabled")
        return self


class AlertsConfig(StrictModel):
    """Phone alerts through ntfy for disks, ZFS and failed jobs."""

    enabled: bool = False
    smart_schedule: str = "(S/../.././02|L/../15/./01)"
    smart_temp_change: int = Field(default=4, ge=0)
    smart_temp_info: int = Field(default=45, ge=0)
    smart_temp_critical: int = Field(default=55, ge=0)
    zed_verbose: bool = True


class NasConfig(StrictModel):
    """The whole NAS, as written in nas.toml."""

    system: SystemConfig
    storage: StorageConfig
    datasets: tuple[DatasetConfig, ...] = Field(min_length=1)
    users: tuple[UserConfig, ...] = ()
    apps: AppsConfig = AppsConfig()
    backup: BackupConfig = BackupConfig()
    alerts: AlertsConfig = AlertsConfig()

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        problems = [
            *_duplicates("dataset", [dataset.name for dataset in self.datasets]),
            *_duplicates("user", [user.name for user in self.users]),
            *self._share_user_problems(),
            *self._backup_problems(),
            *self._apps_problems(),
        ]
        if problems:
            raise ValueError("; ".join(problems))
        return self

    def _share_user_problems(self) -> list[str]:
        known = {user.name for user in self.users}
        return [
            f"dataset {dataset.name!r} shares to unknown user {name!r} (add it under [[users]])"
            for dataset in self.datasets
            if dataset.share
            for name in dataset.share.users
            if name not in known
        ]

    def _backup_problems(self) -> list[str]:
        flagged = [dataset.name for dataset in self.datasets if dataset.backup]
        if flagged and not self.backup.enabled:
            return [f"datasets {flagged} set backup = true but [backup] is not enabled"]
        if self.backup.enabled and not flagged:
            return ["[backup] is enabled but no dataset sets backup = true"]
        return []

    def _apps_problems(self) -> list[str]:
        names = {dataset.name for dataset in self.datasets}
        if self.apps.enabled and self.apps.appdata_dataset not in names:
            return [f"apps need a dataset named {self.apps.appdata_dataset!r} for their data"]
        return []


def _duplicates(kind: str, names: list[str]) -> list[str]:
    counts = Counter(names)
    return [f"{kind} {name!r} is defined more than once" for name, n in counts.items() if n > 1]


def load_config(path: Path) -> NasConfig:
    """Read and validate a nas.toml file.

    Raises:
        ConfigError: The file is missing, is not valid TOML, or fails validation.
    """
    try:
        with path.open("rb") as handle:
            data = tomllib.load(handle)
    except FileNotFoundError as error:
        raise ConfigError(f"{path} not found (create one with: nasctl init)") from error
    except tomllib.TOMLDecodeError as error:
        raise ConfigError(f"{path} is not valid TOML: {error}") from error
    try:
        return NasConfig.model_validate(data)
    except ValidationError as error:
        raise ConfigError(format_validation_error(path, error)) from error


def format_validation_error(path: Path, error: ValidationError) -> str:
    """Turn pydantic errors into one readable line per problem."""
    lines = [f"{path} has {error.error_count()} problem(s):"]
    for detail in error.errors():
        location = ".".join(str(part) for part in detail["loc"]) or "(top level)"
        message = detail["msg"].removeprefix("Value error, ")
        lines.append(f"  {location}: {message}")
    return "\n".join(lines)
