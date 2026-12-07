# Architecture

## Layout

```text
ansible/
  site.yml                 entry playbook (runs every role)
  inventory.yml            the NAS host
  group_vars/nas/          site settings and encrypted secrets
  roles/
    base/                  packages, timezone, auto updates, SSH hardening, UFW
    storage/               ZFS datasets on an existing pool, sanoid snapshots
    samba/                 users, shares, smb.conf
    docker/                Docker Engine, deploys stacks from compose/
    backup/                restic offsite backups, systemd timers
compose/
  <stack>/compose.yml      one directory per app
docs/                      this site (MkDocs Material)
```

## Design decisions

- **Ubuntu Server LTS**: ZFS ships in the kernel, so no DKMS builds on kernel updates.
- **ZFS**: checksums catch silent corruption; snapshots give cheap point-in-time recovery.
  Datasets default to `compression=lz4`, `atime=off`, `xattr=sa`, `acltype=posixacl`.
- **Sanoid** takes and prunes snapshots for datasets with `snapshots: true`.
  Ubuntu's `zfsutils-linux` already schedules a monthly scrub.
- **Pool creation stays manual**: it is destructive and done once.
- **Secrets** live in `group_vars/nas/vault.yml`, encrypted with ansible-vault. CI fails if it is committed unencrypted.
- **Samba** is SMB3 only, LAN only, with no guest access. Shares use a shared group with setgid directories.
- **Backups** follow 3-2-1: live data, local ZFS snapshots, and an encrypted restic copy offsite.
  Each run snapshots the selected datasets under a fixed name and backs up from the snapshot, so
  files are captured at one point in time (safe for app databases) and restic sees stable paths
  for fast incremental runs. `nas-backup` also applies retention (7 daily, 4 weekly, 12 monthly
  by default); a weekly `restic check` reads back 5% of the data to catch corruption.
  Media is excluded by default because it is large and usually replaceable.

## Adding an app

1. Create `compose/<name>/compose.yml`. Use `${APPDATA}` for persistent data and `${TZ}` for the timezone.
2. Add `<name>` to `docker_stacks` in `group_vars/nas/main.yml`.
3. Run `ansible-playbook site.yml --tags docker`.

!!! note
    Ports published by Docker bypass UFW, so any published port is reachable from the whole LAN.

## Roadmap

- Disk health and metrics: Scrutiny, Netdata
- Remote access over Tailscale
- Reverse proxy with TLS (Caddy)
- NFS exports
