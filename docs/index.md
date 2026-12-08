---
# Give the diagram the full page width
hide:
  - navigation
  - toc
---

# NAS-Setup

Describe a home NAS in one `nas.toml`, then run `nasctl apply`. It builds Ubuntu Server with
ZFS, Samba, containerized apps, offsite backups and phone alerts, and the whole box can be
rebuilt from this repository.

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

- [Getting started](getting-started.md): install nasctl, describe the NAS and deploy it
- [Architecture](architecture.md): how the config, roles and apps fit together
