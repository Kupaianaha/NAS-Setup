# NAS-Setup

> Describe your NAS in one `nas.toml`, then run `nasctl apply`. Ubuntu Server, ZFS, Samba, containerized apps, offsite backups and phone alerts, rebuildable from this repo.

[![Lint](https://github.com/Kupaianaha/NAS-Setup/actions/workflows/lint.yml/badge.svg)](https://github.com/Kupaianaha/NAS-Setup/actions/workflows/lint.yml)
[![Docs](https://github.com/Kupaianaha/NAS-Setup/actions/workflows/docs.yml/badge.svg)](https://kupaianaha.github.io/NAS-Setup/)

Documentation: **https://kupaianaha.github.io/NAS-Setup/**

## At a glance

You describe the NAS in `nas.toml`; `nasctl` checks it and has Ansible build the server.

```mermaid
flowchart LR
    subgraph you["You"]
        direction TB
        toml["nas.toml<br/>what the NAS should be"]
        vault["vault.yml<br/>encrypted secrets"]
        nasctl["nasctl<br/>validate · plan · apply"]
        toml --> nasctl
        vault --> nasctl
    end

    nasctl -->|"Ansible over SSH<br/>or --local on the NAS"| nas

    subgraph nas["NAS: Ubuntu Server 24.04 / 26.04"]
        direction TB
        pool[("ZFS pool<br/>mirror or raidz")]
        datasets["Datasets<br/>media · documents · photos · appdata"]
        sanoid["Sanoid<br/>local snapshots"]
        samba["Samba<br/>SMB3, LAN only"]
        docker["Docker apps<br/>Uptime Kuma · Netdata"]
        backup["nas-backup<br/>restic, daily"]
        watch["smartd · ZED · failed jobs"]
        pool --> datasets
        datasets --> sanoid
        datasets --> samba
        datasets --> docker
        datasets --> backup
        pool -. "disk and pool health" .-> watch
    end

    samba --> clients["Computers and phones<br/>on your LAN"]
    backup --> offsite[("Offsite repository<br/>e.g. Backblaze B2")]
    watch --> phone["ntfy alerts<br/>on your phone"]
```

## Overview

| Layer | Choice |
|-------|--------|
| OS | Ubuntu Server 24.04 or 26.04 LTS |
| Storage | ZFS pool with per-purpose datasets, sanoid snapshots |
| File sharing | Samba (SMB3, LAN only) |
| Apps | Docker Compose stacks in [`compose/`](compose/) |
| Monitoring | Phone alerts via ntfy for disk health (smartd), ZFS events (ZED) and failed jobs; Netdata dashboard |
| Backups | restic to an offsite repository (e.g. Backblaze B2), daily with weekly verification |
| Configuration | [`nas.toml`](nas.example.toml), validated and deployed by `nasctl` |
| Provisioning | Ansible playbook in [`ansible/`](ansible/) |

## Quick start

You need a machine for the NAS with a small boot drive plus the data drives, and a workstation
(or the NAS itself) with git and Python 3.12+. Full details are in the
[getting started guide](https://kupaianaha.github.io/NAS-Setup/getting-started/).

**1. Install Ubuntu Server** 24.04 or 26.04 on the boot drive with OpenSSH enabled. Leave the
data drives alone, give the NAS a fixed IP in your router, and copy your SSH key to it:

```bash
ssh-copy-id admin@192.168.1.50
```

**2. Install nasctl** on your workstation, or on the NAS to run everything locally:

```bash
git clone https://github.com/Kupaianaha/NAS-Setup.git && cd NAS-Setup
./bootstrap.sh && source .venv/bin/activate
```

**3. Describe your NAS.** `nasctl init` writes `nas.toml` from the commented
[example](nas.example.toml). Set the address, OS, disks (from `ls -l /dev/disk/by-id/` on the
NAS), pool layout, datasets, users and apps, then check it:

```bash
nasctl init
$EDITOR nas.toml
nasctl validate
```

**4. Add secrets.** This creates an encrypted vault with exactly the entries your config needs
(Samba passwords, restic password and storage keys, ntfy topic). Replace every `change-me`:

```bash
nasctl secrets edit
```

**5. Create the pool** (new disks only). Set `create = true` under `[storage]`, then run the
command below. It lists the disks, makes you type the pool name, and refuses any disk that is not
blank:

```bash
nasctl create-pool -K
```

**6. Deploy.** `plan` is a dry run that shows what would change; `apply` makes it so. `-K` asks
for the admin user's sudo password. Add `--local` to any of these when running on the NAS itself.

```bash
nasctl plan -K
nasctl apply -K
```

**7. Use it.** The NAS now answers to `nas.local` (its hostname, over mDNS). Connect to
`smb://nas.local/media` (macOS) or `\\nas.local\media` (Windows), open Uptime Kuma at
`http://nas.local:3001` and Netdata at `http://nas.local:19999`.
Backups run nightly, and alerts arrive in the ntfy app on your phone, if enabled in `nas.toml`.

To change anything later, edit `nas.toml` and run `nasctl apply -K` again.
Design and layout are in [docs/architecture.md](docs/architecture.md).

## Hardware

| Component | Details |
|-----------|---------|
| Board / CPU | TBD |
| RAM | TBD (ECC recommended for ZFS) |
| Boot drive | TBD (small SSD) |
| Data drives | TBD |

## Development

```bash
pip install -e '.[dev]'
ruff check src tests && ruff format --check src tests && mypy src tests
pylint src && pylint tests --disable=missing-function-docstring,redefined-outer-name
pytest
yamllint --strict . && nasctl -c nas.example.toml render && ansible-lint
mkdocs serve
```

## License

[MIT](LICENSE)
