# NAS-Setup

> Ansible and Docker Compose configuration for a home NAS: Ubuntu Server, ZFS, Samba and containerized apps, rebuildable from this repo.

[![Lint](https://github.com/Kupaianaha/NAS-Setup/actions/workflows/lint.yml/badge.svg)](https://github.com/Kupaianaha/NAS-Setup/actions/workflows/lint.yml)
[![Docs](https://github.com/Kupaianaha/NAS-Setup/actions/workflows/docs.yml/badge.svg)](https://github.com/Kupaianaha/NAS-Setup/actions/workflows/docs.yml)

## Overview

| Layer | Choice |
|-------|--------|
| OS | Ubuntu Server LTS |
| Storage | ZFS pool with per-purpose datasets, sanoid snapshots |
| File sharing | Samba (SMB3, LAN only) |
| Apps | Docker Compose stacks in [`compose/`](compose/) |
| Monitoring | Phone alerts via ntfy for disk health (smartd), ZFS events (ZED) and failed jobs; Netdata dashboard |
| Backups | restic to an offsite repository (e.g. Backblaze B2), daily with weekly verification |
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
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cd ansible
ansible-galaxy collection install -r requirements.yml
ansible-playbook site.yml --ask-vault-pass --ask-become-pass --check --diff
```

First-time setup (OS install, creating the ZFS pool, secrets) is in [docs/getting-started.md](docs/getting-started.md).
Design and layout are in [docs/architecture.md](docs/architecture.md).

## Development

```bash
yamllint --strict .
ansible-lint
mkdocs serve
```

## License

[MIT](LICENSE)
