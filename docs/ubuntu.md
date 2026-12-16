# Ubuntu NAS (fallback)

The Ansible playbook in `ansible/` builds the same NAS as the [TrueNAS setup](truenas.md) on plain
Ubuntu Server: ZFS with snapshots, Samba shares, Docker apps, restic offsite backups and phone
alerts. Use it to switch away from TrueNAS (see [Switching](switching.md)) or to build a new NAS
from scratch. Both setups follow the same [shared rules](switching.md#what-both-setups-share), so
the pool can move back to TrueNAS just as easily.

## 1. Install the server

1. Install Ubuntu Server 24.04 or 26.04 LTS on the boot drive (leave the data drives alone).
2. Create an admin user named `nasadmin` during install and enable OpenSSH. Avoid `admin`:
   Ubuntu already has a system group with that name, so the user cannot be created.
3. Give the NAS a fixed IP address, for example with a DHCP reservation in your router.
   These docs use `192.168.1.50`; replace it with yours. After the first `make apply` the NAS is
   also reachable as `nas.local`.
4. Copy your SSH key to it (run `ssh-keygen` first if you have none):
   `ssh-copy-id nasadmin@192.168.1.50`. Do this even when running the playbook on the NAS itself.

> **Warning:** the firewall only allows SSH from `nas_lan_cidr`, and the playbook turns off SSH
> password login unless `base_ssh_disable_password_auth: false`. It refuses to do that if the admin
> user has no `authorized_keys`, so you cannot lock yourself out.

## 2. Install the tools

Run the playbook from a workstation over SSH, or on the NAS itself by adding `LOCAL=1` to every
`make` command. Either machine needs git, make and Python 3.12 or newer:

```bash
sudo apt install git make python3-venv     # on Ubuntu; macOS has them with the Xcode tools
git clone https://github.com/Kupaianaha/NAS-Setup.git && cd NAS-Setup
make setup
```

`make setup` installs Ansible into `.venv` and copies `ansible/inventory.example.yml` to
`ansible/inventory.yml`, which is gitignored.

## 3. Describe the NAS

Edit `ansible/inventory.yml`. Every setting is commented, and optional ones are listed at their
defaults. Any variable in `ansible/roles/*/defaults/main.yml` can be overridden there too.

Find stable disk names with `ls -l /dev/disk/by-id/` on the NAS (use the whole-disk entries, not
`-part1`). Pick a layout:

| Layout | Disks | Usable space | Survives |
|--------|-------|--------------|----------|
| single | 1 | 100% | nothing |
| mirror | 2+ | one disk | all but one disk |
| raidz1 | 3+ | N-1 disks | 1 disk failure |
| raidz2 | 4+ | N-2 disks | 2 disk failures |
| raidz3 | 5+ | N-3 disks | 3 disk failures |

Every run starts by checking the inventory and vault: enough disks for the layout, stable disk
names, shares only for known users, a password for every user, backup and alert settings, apps
that exist under `compose/`, and no `change-me` left in the vault.

## 4. Add secrets

```bash
make vault
```

The first time, this copies `ansible/vault.example.yml` to `ansible/group_vars/nas/vault.yml`,
encrypts it with a password you choose, and opens it in your editor. Replace every `change-me` and
remove entries for features you do not use. Later runs open it for editing. CI fails if the vault
is ever committed unencrypted.

> **Note:** Samba passwords from the vault are only used when an account is first created. To
> change one later, run `sudo smbpasswd nasuser` on the NAS and update the vault to match.

### Offsite backups

1. Create a private Backblaze B2 bucket and an application key limited to that bucket, or reuse
   the TrueNAS one. restic writes to the bucket's `restic/` folder, so it never touches TrueNAS's
   `truenas/` folder (any restic backend works; set `nas_backup_repository` to match).
2. In the vault, put the key ID in `vault_restic_env.AWS_ACCESS_KEY_ID`, the application key in
   `AWS_SECRET_ACCESS_KEY`, and a strong `vault_restic_password`.
3. Save the restic password in a password manager as well. If the NAS dies, the backups cannot be
   decrypted without it.
4. Choose what goes offsite with `backup: true` on each dataset.
5. Optional: set `backup_healthcheck_url` to a [healthchecks.io](https://healthchecks.io) check so
   you hear about backups that fail or stop running.

### Alerts

1. Install the [ntfy](https://ntfy.sh) app on your phone and subscribe to a topic with a long,
   random name (anyone who knows the name can read it). Or self-host ntfy and use a token.
2. Set `vault_ntfy_url` (and `vault_ntfy_token` if needed) in the vault.
3. The first run sends a test alert; if it never arrives, check `journalctl -t nas-notify`.

## 5. Create or import the pool

**New disks:** run `make create-pool`. It lists the disks, asks you to type the pool name, and then
the server checks that every disk is present and blank. A disk with partitions or any filesystem,
RAID or ZFS signature stops the run before anything is written.

**Existing pool** (for example from TrueNAS): follow [TrueNAS to Ubuntu](switching.md#truenas-to-ubuntu)
instead. `nas_pool_layout` and `nas_pool_disks` are only used to create a pool, so they can stay
as they are.

Pools are created with `compatibility=openzfs-2.2`, and `make apply` sets it on an imported pool,
so neither Ubuntu nor TrueNAS can enable ZFS features the other cannot read. `make apply` never
creates a pool; it stops if the pool is missing.

## 6. Run

```bash
make plan                          # dry run: show what would change
make apply                         # configure the NAS
make apply ARGS="--tags samba"     # one part only; any ansible-playbook option works
make apply LOCAL=1                 # when running on the NAS itself
```

Each run asks for the admin user's sudo password (press Enter if sudo needs none) and, once the
vault exists, the vault password. Use `make plan` once the NAS is set up: on a fresh server it stops
at the first service whose package `apply` would install, so go straight to `make apply` there.

## 7. Use it

The NAS advertises itself as `nas.local` over mDNS (Avahi), and its shares appear in the macOS
Finder sidebar. macOS, Windows 10+ and most Linux desktops resolve `.local` names; if yours does
not, use the IP instead.

- SMB: `smb://nas.local/media` (macOS) or `\\nas.local\media` (Windows)
- Linux: `sudo mount -t cifs //nas.local/media /mnt/media -o username=nasuser`
- Apps: `http://nas.local:<port>`, see below

### Apps

Apps are optional: list the ones you want in `nas_apps` and run `make apply`. With an empty list the
NAS is storage only and Docker is not even installed. Taking an app out of the list stops it on the
next `make apply` and keeps its data in `appdata/<app>`, so adding it back picks up where it left off.

| App | What it does | Address | Reads | First visit |
|---|---|---|---|---|
| Uptime Kuma | Checks that services are up | `:3001` | | Create the admin account |
| Netdata | Live system metrics | `:19999` | | (Ubuntu only) |
| Jellyfin | Movies, shows and music | `:8096` | `media` (read-only) | Wizard; add libraries `/media/movies`, `/media/shows`, `/media/music` |
| Immich | Phone photo backup and search | `:2283` | `photos` (read-only) | Create the admin; add `/mnt/photos` as an External Library to show existing photos |
| Navidrome | Music streaming | `:4533` | `media/music` (read-only) | Create the admin account |
| Audiobookshelf | Audiobooks and podcasts | `:13378` | `media/audiobooks`, writes `media/podcasts` | Create the root user; add libraries `/audiobooks` and `/podcasts` |
| Nextcloud | File sync, calendar, contacts | `:8080` | | Log in as `admin` with `ADMIN_PASSWORD` from the vault |

- **Media folders:** apps create the folders they read (`media/movies`, `media/music` and so on) as
  group-writable for `nasusers`, so you can fill them over SMB.
- **Secrets:** Immich and Nextcloud need a database password in the vault, under
  `vault_app_secrets` (letters and digits only); Nextcloud also needs a first admin password. Keep
  the database passwords in your password manager too: the databases remember them, so the TrueNAS
  install needs the same ones.
- **Resources:** Immich's machine learning wants about 4 GB of RAM to itself. Jellyfin converts video
  that a device cannot play directly; for that to be smooth, use an Intel CPU with Quick Sync (or an
  AMD GPU) and uncomment the `devices` lines in `compose/jellyfin/compose.yml`.
- **Backups:** app data in `appdata` (including Immich uploads and both databases) is snapshotted
  and backed up offsite. Caches and Jellyfin's transcodes live in Docker volumes and are not.

## 8. Backups and restores

The playbook creates the restic repository on first run, then a timer backs up daily at 03:30 and
another verifies 5% of the repository every Sunday.

```bash
sudo systemctl start nas-backup              # run a backup now
journalctl -u nas-backup -e                  # see how it went
systemctl list-timers 'nas-backup*'          # next scheduled runs
sudo nas-restic snapshots                    # list backups
```

Backups are read from a ZFS snapshot, so paths in the repository look like
`/tank/documents/.zfs/snapshot/restic-backup/...`. To restore:

```bash
sudo nas-restic restore latest --target /tmp/restore \
  --include /tank/documents/.zfs/snapshot/restic-backup/taxes
```

> **Tip:** for recent mistakes, local ZFS snapshots are faster: browse
> `/tank/documents/.zfs/snapshot/` and copy the file back. Use restic when the pool is gone.

Test a restore every few months; a backup you have never restored is a guess.

## 9. Alerts

You get a phone alert when:

- a disk reports SMART problems, fails a self-test or runs hot (smartd)
- a pool degrades, a disk faults, or a scrub or resilver finishes (ZED)
- a backup, backup check, snapshot job, smartd or ZED fails (systemd)

```bash
echo "hello" | sudo nas-notify "Test alert"           # send one by hand
sudo systemctl start nas-unit-failed@test.service    # test the failed-job path
journalctl -t nas-notify                             # every alert is also logged here
```

## How it works

```text
ansible/
  inventory.example.yml    commented settings; copied to inventory.yml (gitignored)
  vault.example.yml        secrets template; make vault encrypts it as group_vars/nas/vault.yml
  preflight.yml            checks the inventory and vault before every run
  site.yml                 main playbook; skips roles the inventory does not use
  create-pool.yml          the only playbook that creates a pool
  roles/
    base/                  packages, timezone, auto updates, SSH hardening, UFW, mDNS
    storage/               guarded pool creation, ZFS datasets, sanoid snapshots
    samba/                 users, shares, smb.conf
    docker/                Docker Engine, deploys apps from compose/
    backup/                restic offsite backups, systemd timers
    monitoring/            smartd, ZED and failed-unit alerts through ntfy
```

- **One list of datasets:** each `nas_datasets` entry controls its snapshots, share and backup, so a
  folder is described once. The roles work out the Samba shares and backup list from it.
- **ZFS** datasets default to `compression=lz4`, `atime=off`, `xattr=sa`, `acltype=posixacl`.
  Sanoid keeps 24 hourly, 30 daily and 6 monthly snapshots of datasets with snapshots on, and
  Ubuntu's `zfsutils-linux` already schedules a monthly scrub.
- **Pool creation is guarded:** only `create-pool.yml` can create one, after you type the pool name,
  and every disk must be blank (no partitions, no filesystem, RAID or ZFS signatures).
- **Samba** is SMB3 only, LAN only, with no guest access. Shares use a shared `nasusers` group
  (GID 3000) with setgid directories, and users have fixed UIDs from 3000, matching TrueNAS so file
  ownership survives a switch.
- **Backups** follow 3-2-1: live data, local ZFS snapshots, and an encrypted restic copy offsite.
  Each run snapshots the selected datasets under a fixed name and backs up from the snapshot, so
  files are captured at one point in time (safe for app databases) and restic sees stable paths
  for fast incremental runs. `nas-backup` also applies retention (7 daily, 4 weekly, 12 monthly by
  default).
- **Alerts** go through one command, `nas-notify`, which posts to ntfy and logs to the journal.
  smartd calls it through an exec hook; ZED uses it as its "mail program", which reuses the stock
  ZFS event scripts; watched systemd units get an `OnFailure=` drop-in.
- **Netdata** runs on the host network so UFW controls its port, and without the Docker socket,
  which would give it root on the host.

### Adding an app

1. Create `compose/<name>/compose.yml`. Use `${APPDATA}` for persistent data (it becomes
   `/tank/appdata/<name>`), `${POOL}` for the pool (`/tank`) and `${TZ}` for the timezone.
   `${NAS_HOST}` and `${NAS_IP}` hold the NAS's name and address. Do not use an `env_file`: TrueNAS
   installs the same file by pasting it, with no `.env` next to it.
2. If it uses `network_mode: host`, declare its ports at the top of the file so the playbook opens
   them to the LAN:

   ```yaml
   x-nas:
     firewall_ports: [8080]
   ```

   Under the same `x-nas` key, `folders` lists pool folders the app needs (created group-writable
   for `nasusers`) and `secrets` lists variables whose values come from `vault_app_secrets.<name>`.

3. Add `<name>` to `nas_apps` in `ansible/inventory.yml`.
4. Run `make apply ARGS="--tags docker"`.

> **Note:** ports published by Docker bypass UFW, so any published port is reachable from the whole
> LAN.
