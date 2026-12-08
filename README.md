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

## Hardware

| Component | Details |
|-----------|---------|
| Board / CPU | TBD |
| RAM | TBD (ECC recommended for ZFS) |
| Boot drive | TBD (small SSD) |
| Data drives | TBD |

## Quick start

```bash
git clone git@github.com:Kupaianaha/NAS-Setup.git && cd NAS-Setup
./bootstrap.sh && source .venv/bin/activate
nasctl init          # writes nas.toml; describe your NAS there
nasctl validate
nasctl secrets edit
nasctl plan -K       # dry run; add --local when running on the NAS itself
nasctl apply -K
```

First-time setup (OS install, pool creation, secrets) is in [docs/getting-started.md](docs/getting-started.md).
Design and layout are in [docs/architecture.md](docs/architecture.md).

## Development

```bash
pip install -e '.[dev]'
pytest && mypy src tests && ruff check src tests && pylint src
yamllint --strict . && nasctl -c nas.example.toml render && ansible-lint
mkdocs serve
```

## License

[MIT](LICENSE)
