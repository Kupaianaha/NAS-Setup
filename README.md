# NAS-Setup

> My home NAS: TrueNAS SCALE today, with a ready-to-run Ubuntu + Ansible setup to switch to.
> Both use the same ZFS pool, datasets and apps, so switching means importing the pool, not
> copying data.

[![Lint](https://github.com/Kupaianaha/NAS-Setup/actions/workflows/lint.yml/badge.svg)](https://github.com/Kupaianaha/NAS-Setup/actions/workflows/lint.yml)

## At a glance

```mermaid
flowchart LR
    subgraph repo["This repo"]
        direction TB
        guide["docs/truenas.md<br/>setup checklist"]
        apps["compose/<br/>app definitions"]
        playbook["ansible/<br/>Ubuntu playbook"]
    end

    subgraph primary["Primary: TrueNAS SCALE"]
        truenas["Web UI<br/>shares · snapshots · apps<br/>Cloud Sync · alerts"]
    end

    subgraph fallback["Fallback: Ubuntu Server"]
        ubuntu["Samba · sanoid · Docker<br/>restic · ntfy alerts"]
    end

    pool[("ZFS pool<br/>media · documents · photos · appdata")]

    guide --> truenas
    apps --> truenas
    apps --> ubuntu
    playbook -->|"make apply"| ubuntu
    truenas --> pool
    ubuntu --> pool
    truenas <-.->|"switch either way:<br/>export, then import the pool"| ubuntu
    pool --> clients["Computers and phones<br/>on your LAN"]
    pool --> offsite[("Offsite backup<br/>Backblaze B2")]
```

| | TrueNAS SCALE (primary) | Ubuntu + Ansible (fallback) |
|---|---|---|
| Set up with | Web UI, following [docs/truenas.md](docs/truenas.md) | `make apply`, following [docs/ubuntu.md](docs/ubuntu.md) |
| Users | Group `nasusers` (GID 3000), users from UID 3000 | Same IDs, set in the inventory |
| Storage | ZFS pool `tank` with datasets media, documents, photos, appdata | Same pool, imported or created |
| Snapshots | Periodic snapshot tasks | sanoid |
| Shares | SMB, LAN only | Samba (SMB3), LAN only |
| Apps (optional) | Jellyfin, Immich, Navidrome, Audiobookshelf, Nextcloud, Uptime Kuma, from `compose/` | The same apps, listed in `nas_apps` |
| Offsite backup | Cloud Sync to `truenas/` in a Backblaze B2 bucket | restic to `restic/` in the same bucket |
| Alerts | Built-in alerts, to ntfy by email | smartd, ZED and failed jobs to ntfy |

## Quick start

**TrueNAS SCALE:** install it on a small boot SSD, then work through
[docs/truenas.md](docs/truenas.md): pool, datasets, user and shares, snapshots, offsite backup,
alerts and apps.

**Ubuntu + Ansible:** install Ubuntu Server 24.04 or 26.04 with OpenSSH, give it a fixed IP, and
copy your SSH key to it (`ssh-copy-id nasadmin@192.168.1.50`). Then, on your workstation or the NAS:

```bash
git clone https://github.com/Kupaianaha/NAS-Setup.git && cd NAS-Setup
make setup          # Ansible into .venv; creates ansible/inventory.yml
$EDITOR ansible/inventory.yml
make vault          # encrypted secrets: Samba passwords, B2 keys, ntfy topic
make create-pool    # new disks only; asks you to type the pool name
make apply          # add LOCAL=1 to any of these when running on the NAS itself
```

The NAS is then at `smb://nas.local/media`, with the apps listed in `nas_apps` on their ports
([list](docs/ubuntu.md#apps)). Apps are optional: an empty `nas_apps` gives a storage-only NAS.
To change anything later, edit `ansible/inventory.yml`, preview with `make plan`, and run
`make apply`. The full guide, including backups, restores and alerts, is
[docs/ubuntu.md](docs/ubuntu.md).

## Switching

Both setups follow the same rules (pool features, ACLs, user and group IDs, share names, app
folders, backup folders), so moving between them in either direction is an export and an import
with nothing to copy. [docs/switching.md](docs/switching.md) lists the rules and the steps.

## Layout

```text
docs/truenas.md      TrueNAS setup checklist
docs/switching.md    the rules both setups share, and how to switch either way
docs/ubuntu.md       Ubuntu setup guide and how the playbook works
compose/             one folder per app, used by both
ansible/             playbook, roles and example inventory for Ubuntu
Makefile             setup, vault, plan, apply, create-pool, lint
```

## Hardware

| Component | Details |
|-----------|---------|
| Board / CPU | TBD |
| RAM | TBD (8 GB minimum for TrueNAS; ECC recommended for ZFS) |
| Boot drive | TBD (small SSD) |
| Data drives | TBD |

## Development

```bash
make setup
make lint           # yamllint and ansible-lint
```

## License

[MIT](LICENSE)
