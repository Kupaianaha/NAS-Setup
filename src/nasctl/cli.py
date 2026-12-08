"""nasctl: validate nas.toml and deploy it to the NAS with Ansible."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from nasctl.apps import discover_apps
from nasctl.config import ConfigError, DatasetConfig, NasConfig, load_config
from nasctl.project import Project, ProjectNotFoundError
from nasctl.render import UnknownAppError, build_inventory, write_inventory
from nasctl.runner import ToolNotFoundError, ensure_collections, playbook_command, run
from nasctl.secrets import edit_vault, render_skeleton

PASSTHROUGH_COMMANDS = frozenset({"plan", "apply", "create-pool"})
STORAGE_TAG = "storage"

type Handler = Callable[[argparse.Namespace, Sequence[str]], int]


@dataclass(frozen=True)
class Context:
    """The checkout being used and the config file it reads."""

    project: Project
    config_path: Path

    @classmethod
    def from_args(cls, args: argparse.Namespace) -> Context:
        """Locate the checkout from the working directory and resolve --config."""
        project = Project.find(Path.cwd())
        config_path: Path = args.config or project.default_config
        return cls(project, config_path)

    def load(self) -> NasConfig:
        """Read and validate the config file."""
        return load_config(self.config_path)


def main(argv: Sequence[str] | None = None) -> int:
    """Run nasctl and return its exit status."""
    parser = _build_parser()
    args, passthrough = parser.parse_known_args(argv)
    if passthrough and args.command not in PASSTHROUGH_COMMANDS:
        parser.error(f"unrecognized arguments: {' '.join(passthrough)}")
    handler: Handler = args.handler
    try:
        return handler(args, passthrough)
    except (ConfigError, ProjectNotFoundError, UnknownAppError, ToolNotFoundError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nasctl",
        description="Describe the NAS in nas.toml, then deploy it with Ansible.",
        epilog="plan, apply and create-pool pass unknown options to ansible-playbook (e.g. -K).",
    )
    parser.add_argument("-c", "--config", type=Path, help="config file (default: nas.toml)")
    # Repeat --config on every subcommand so it works on either side of the command name;
    # SUPPRESS keeps a subcommand from resetting a value given before it
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "-c", "--config", type=Path, default=argparse.SUPPRESS, help=argparse.SUPPRESS
    )
    commands = parser.add_subparsers(dest="command", required=True)

    init = commands.add_parser(
        "init", parents=[common], help="write a starter nas.toml from the example"
    )
    init.add_argument("--force", action="store_true", help="overwrite an existing file")
    init.set_defaults(handler=_cmd_init)

    commands.add_parser("validate", parents=[common], help="check nas.toml").set_defaults(
        handler=_cmd_validate
    )

    for name, handler, summary in (
        ("render", _cmd_render, "write the Ansible inventory without running anything"),
        ("plan", _cmd_plan, "dry run: show what would change on the NAS"),
        ("apply", _cmd_apply, "configure the NAS"),
        ("create-pool", _cmd_create_pool, "create the ZFS pool after typed confirmation"),
    ):
        command = commands.add_parser(name, parents=[common], help=summary)
        command.add_argument(
            "--local", action="store_true", help="configure this machine instead of using SSH"
        )
        command.set_defaults(handler=handler)

    secrets = commands.add_parser("secrets", help="manage the encrypted vault")
    secrets_commands = secrets.add_subparsers(dest="secrets_command", required=True)
    secrets_commands.add_parser(
        "edit", parents=[common], help="create or edit the vault"
    ).set_defaults(handler=_cmd_secrets_edit)
    secrets_commands.add_parser(
        "template", parents=[common], help="print the vault entries this config needs"
    ).set_defaults(handler=_cmd_secrets_template)

    schema = commands.add_parser("schema", help="print the JSON Schema for nas.toml")
    schema.add_argument("--write", action="store_true", help="update nas.schema.json")
    schema.set_defaults(handler=_cmd_schema)
    return parser


def _cmd_init(args: argparse.Namespace, _passthrough: Sequence[str]) -> int:
    context = Context.from_args(args)
    if context.config_path.exists() and not args.force:
        print(f"error: {context.config_path} exists (use --force to replace it)", file=sys.stderr)
        return 1
    shutil.copyfile(context.project.example_config, context.config_path)
    print(f"Wrote {context.config_path}. Edit it, then run: nasctl validate")
    return 0


def _cmd_validate(args: argparse.Namespace, _passthrough: Sequence[str]) -> int:
    context = Context.from_args(args)
    config = context.load()
    build_inventory(config, discover_apps(context.project.compose_dir), local=False)
    print(f"{context.config_path} is valid")
    print(_summary(config))
    return 0


def _cmd_render(args: argparse.Namespace, _passthrough: Sequence[str]) -> int:
    context = Context.from_args(args)
    _render(context, local=args.local)
    print(f"Wrote {context.project.inventory_path}")
    return 0


def _cmd_plan(args: argparse.Namespace, passthrough: Sequence[str]) -> int:
    return _deploy(Context.from_args(args), local=args.local, check=True, passthrough=passthrough)


def _cmd_apply(args: argparse.Namespace, passthrough: Sequence[str]) -> int:
    return _deploy(Context.from_args(args), local=args.local, check=False, passthrough=passthrough)


def _cmd_create_pool(args: argparse.Namespace, passthrough: Sequence[str]) -> int:
    context = Context.from_args(args)
    storage = context.load().storage
    if not storage.create:
        print("error: set create = true under [storage] to allow pool creation", file=sys.stderr)
        return 1
    print(f"This creates ZFS pool {storage.pool!r} ({storage.layout.value}) and ERASES:")
    for disk in storage.disks:
        print(f"  {disk}")
    print("The server refuses disks that have partitions or filesystem signatures.")
    try:
        typed = input(f"Type the pool name ({storage.pool}) to continue: ")
    except EOFError:
        typed = ""
    if typed.strip() != storage.pool:
        print("Confirmation did not match; nothing was changed.")
        return 1
    return _deploy(
        context,
        local=args.local,
        check=False,
        passthrough=["--tags", STORAGE_TAG, *passthrough],
        extra_vars={"storage_create_confirm": storage.pool},
    )


def _cmd_secrets_edit(args: argparse.Namespace, _passthrough: Sequence[str]) -> int:
    context = Context.from_args(args)
    project = context.project
    return edit_vault(context.load(), project.vault_path, project.ansible_dir)


def _cmd_secrets_template(args: argparse.Namespace, _passthrough: Sequence[str]) -> int:
    print(render_skeleton(Context.from_args(args).load()), end="")
    return 0


def _cmd_schema(args: argparse.Namespace, _passthrough: Sequence[str]) -> int:
    schema = schema_text()
    if not args.write:
        print(schema, end="")
        return 0
    path = Project.find(Path.cwd()).schema_path
    path.write_text(schema, encoding="utf-8")
    print(f"Wrote {path}")
    return 0


def schema_text() -> str:
    """Return the JSON Schema for nas.toml as formatted JSON."""
    return json.dumps(NasConfig.model_json_schema(), indent=2) + "\n"


def _render(context: Context, *, local: bool) -> None:
    config = context.load()
    apps = discover_apps(context.project.compose_dir)
    write_inventory(build_inventory(config, apps, local=local), context.project.inventory_path)


def _deploy(
    context: Context,
    *,
    local: bool,
    check: bool,
    passthrough: Sequence[str],
    extra_vars: dict[str, object] | None = None,
) -> int:
    _render(context, local=local)
    status = ensure_collections(context.project)
    if status != 0:
        return status
    command = playbook_command(
        context.project, check=check, extra_vars=extra_vars, passthrough=passthrough
    )
    return run(command, cwd=context.project.ansible_dir)


def _summary(config: NasConfig) -> str:
    system, storage = config.system, config.storage
    lines = [
        f"  host:     {system.hostname} ({system.os.value}), "
        f"ssh {system.admin_user}@{system.address}",
        f"  storage:  {storage.backend} {storage.layout.value} pool {storage.pool!r} "
        f"on {len(storage.disks)} disk(s)" + (", may be created" if storage.create else ""),
        "  datasets: " + ", ".join(_describe_dataset(dataset) for dataset in config.datasets),
        "  apps:     " + (", ".join(config.apps.enabled) or "none"),
        "  backup:   " + (config.backup.repository if config.backup.enabled else "off"),
        "  alerts:   " + ("ntfy" if config.alerts.enabled else "off"),
    ]
    return "\n".join(lines)


def _describe_dataset(dataset: DatasetConfig) -> str:
    flags = [
        flag
        for flag, enabled in (
            ("snapshots", dataset.snapshots),
            ("shared", dataset.share is not None),
            ("backup", dataset.backup),
        )
        if enabled
    ]
    return f"{dataset.name} [{', '.join(flags)}]" if flags else dataset.name
