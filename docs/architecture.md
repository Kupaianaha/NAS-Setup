# Architecture

## How it fits together

```text
nas.toml --> nasctl validate --> ansible/generated/inventory.yml --> ansible-playbook site.yml
             (schema + cross-checks)   (every role variable)          (roles chosen by config)
```

`nas.toml` is the only file you edit. `nasctl` validates it with a pydantic model, then writes an
Ansible inventory holding every variable the roles use. Secrets stay in the ansible-vault file and
are referenced from the inventory, never copied into it.

## Layout

```text
nas.example.toml           commented starting point for nas.toml
nas.schema.json            JSON Schema for editor autocomplete (nasctl schema --write)
bootstrap.sh               install nasctl into .venv
src/nasctl/                the CLI: config model, inventory rendering, Ansible runner
tests/                     pytest suite for nasctl
ansible/
  site.yml                 entry playbook; skips roles the config does not enable
  generated/               inventory written by nasctl (gitignored)
  group_vars/nas/vault.yml encrypted secrets
  roles/
    base/                  packages, timezone, auto updates, SSH hardening, UFW, mDNS
    storage/               guarded pool creation, ZFS datasets, sanoid snapshots
    samba/                 users, shares, smb.conf
    docker/                Docker Engine, deploys stacks from compose/
    backup/                restic offsite backups, systemd timers
    monitoring/            smartd, ZED and failed-unit alerts through ntfy
compose/
  <stack>/compose.yml      one directory per app
docs/                      this site (MkDocs Material)
```

## Design decisions

- **One config file**: each `[[datasets]]` entry controls its snapshots, share and backup, so a
  folder is described once. Unknown keys are errors, which catches typos before deployment.
- **Storage is pluggable by design**: `[storage] backend = "zfs"` is the only backend today. The
  config model is ready to grow a discriminated union (e.g. mdadm) without breaking existing files.
- **Ubuntu Server 24.04 or 26.04 LTS**: ZFS ships in the kernel, so no DKMS builds on kernel
  updates. The playbook stops if the server's release differs from `system.os`.
- **ZFS**: checksums catch silent corruption; snapshots give cheap point-in-time recovery.
  Datasets default to `compression=lz4`, `atime=off`, `xattr=sa`, `acltype=posixacl`.
- **Sanoid** takes and prunes snapshots for datasets with `snapshots = true`, keeping 24 hourly,
  30 daily and 6 monthly. Ubuntu's `zfsutils-linux` already schedules a monthly scrub.
- **Pool creation is guarded**: it needs `create = true` in nas.toml, every disk must be blank
  (no partitions, no filesystem, RAID or ZFS signatures), and `nasctl create-pool` makes you type
  the pool name. Anything less and the playbook stops before touching a disk.
- **Secrets** live in `group_vars/nas/vault.yml`, encrypted with ansible-vault. `nasctl secrets edit`
  seeds it with exactly the entries the config needs. CI fails if it is committed unencrypted.
- **Runs two ways**: from a workstation over SSH, or on the NAS itself with `--local`.
- **Samba** is SMB3 only, LAN only, with no guest access. Shares use a shared group with setgid directories.
- **Backups** follow 3-2-1: live data, local ZFS snapshots, and an encrypted restic copy offsite.
  Each run snapshots the selected datasets under a fixed name and backs up from the snapshot, so
  files are captured at one point in time (safe for app databases) and restic sees stable paths
  for fast incremental runs. `nas-backup` also applies retention (7 daily, 4 weekly, 12 monthly
  by default); a weekly `restic check` reads back 5% of the data to catch corruption.
  Only datasets with `backup = true` go offsite; the example leaves media out because it is large
  and usually replaceable.
- **Alerts** go through one command, `nas-notify`, which posts to ntfy and logs to the journal.
  smartd calls it through an exec hook; ZED uses it as its "mail program", which reuses the stock
  ZFS event scripts on any OpenZFS version; watched systemd units get an `OnFailure=` drop-in.
- **Netdata** runs on the host network so UFW controls its port, and without the Docker socket,
  which would give it root on the host. Its metric history lives in a Docker volume, outside
  `appdata`, so it is not snapshotted or backed up.

## Adding an app

1. Create `compose/<name>/compose.yml`. Use `${APPDATA}` for persistent data and `${TZ}` for the timezone.
2. If it uses `network_mode: host`, declare its ports at the top of the file so nasctl opens
   them to the LAN:
   ```yaml
   x-nas:
     firewall_ports: [8080]
   ```
3. Add `<name>` to `[apps] enabled` in nas.toml.
4. Run `nasctl apply -K --tags docker`.

!!! note
    Ports published by Docker bypass UFW, so any published port is reachable from the whole LAN.

## Roadmap

- Other storage backends (mdadm RAID, mergerfs + SnapRAID)
- Full playbook test in a 26.04 VM with virtual disks
- SMART history dashboard (Scrutiny)
- Remote access over Tailscale
- Reverse proxy with TLS (Caddy)
- NFS exports
