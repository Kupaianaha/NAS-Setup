# TrueNAS SCALE (primary)

A checklist for setting up TrueNAS SCALE so it matches the [Ubuntu playbook](ubuntu.md) exactly:
the same pool, datasets, user and group IDs, shares and app folders. Because the two match,
[switching](switching.md) in either direction is an export and an import, with nothing to copy
or fix.

> **Note:** recent releases are named TrueNAS Community Edition. Menu locations below match recent
> versions but move between releases; if one is not where this says, search the TrueNAS
> documentation for the setting's name.

## 1. Install

- TrueNAS takes a whole boot drive: use a small SSD, separate from the data disks. When the
  installer asks where to install, select only that SSD.
- Plan on at least 8 GB of RAM.
- Install from the ISO, set the admin password, then open the web UI at the address the console
  shows. Reserve that IP in your router (a DHCP reservation, not a static IP set on the NAS), so
  Ubuntu gets the same address on the same hardware.
- Set the hostname to `nas` (Network, Global Configuration) and your timezone (System, General
  Settings).

## 2. Create the pool

Create the pool from the shell rather than the Storage page. This is the only way to limit it to
ZFS features that Ubuntu can also read. A pool created in the UI has newer features turned on; it
still imports on Ubuntu until one of them is used (RAIDZ expansion, dedup or very long file names,
for example), and after that it no longer does.

1. Open System, Shell and find the data disks' stable names with `ls -l /dev/disk/by-id/` (use
   the whole-disk entries, not `-part1`).
2. Create the pool with the same settings the Ubuntu playbook uses (RAIDZ2 here; use `mirror` for
   two disks, see the [layout table](ubuntu.md#3-describe-the-nas)). **This erases the disks.**

   ```bash
   sudo zpool create -R /mnt -o ashift=12 -o compatibility=openzfs-2.2 \
     -O compression=lz4 -O atime=off -O xattr=sa -O acltype=posixacl \
     tank raidz2 \
     /dev/disk/by-id/ata-DISK_1 /dev/disk/by-id/ata-DISK_2 \
     /dev/disk/by-id/ata-DISK_3 /dev/disk/by-id/ata-DISK_4
   sudo zpool export tank
   ```

3. Storage, Import Pool, select `tank`.

`compatibility=openzfs-2.2` stops TrueNAS from ever enabling ZFS features that Ubuntu 24.04 or
26.04 cannot read, including through the **Upgrade** button TrueNAS shows after updates. Leave
encryption off: an encrypted pool cannot be opened on Ubuntu without its key.

## 3. Create the datasets

Datasets, Add Dataset under `tank`: `media`, `documents`, `photos` and `appdata`.

- Dataset preset: **Generic**, which keeps POSIX ACLs. Do not pick the SMB preset: it switches to
  NFSv4 ACLs, which Ubuntu cannot read.
- Leave encryption off.
- Optional: set the record size of `media` to 1M; large records suit big files.

## 4. Add the group and user

Use the same IDs as the Ubuntu setup, so every file keeps its owner after a switch.

1. Credentials, Groups, Add: name `nasusers`, GID `3000`.
2. Credentials, Users, Add: name `nasuser`, UID `3000`, untick **Create New Primary Group**, pick
   `nasusers` as the primary group, and tick **SMB User**. Store the password in your password
   manager; the Ubuntu vault uses the same one, so devices stay signed in after a switch.
3. Further users count up from UID 3001, and go in `nas_users` in the Ubuntu inventory with the
   same numbers.
4. Give the share group the share folders, exactly as the Ubuntu playbook does (System, Shell):

   ```bash
   sudo chown root:nasusers /mnt/tank/media /mnt/tank/documents /mnt/tank/photos
   sudo chmod 2775 /mnt/tank/media /mnt/tank/documents /mnt/tank/photos
   ```

## 5. Add the shares

- Shares, Windows (SMB) Shares, Add: one share per dataset, named after it (`media`, `documents`,
  `photos`). The names must match the Ubuntu setup so devices keep working after a switch.
- System, Services, SMB: turn on **Apple SMB2/3 Protocol Extensions**, matching the Ubuntu Samba
  settings for Macs.

Connect with `smb://nas.local/media` (macOS) or `\\nas.local\media` (Windows).

## 6. Schedule snapshots

Data Protection, Periodic Snapshot Tasks. Match the Ubuntu setup's retention for `documents`,
`photos` and `appdata` (skip `media`):

| Schedule | Keep for |
|----------|----------|
| Hourly | 1 day |
| Daily | 30 days |
| Monthly | 6 months |

TrueNAS schedules pool scrubs on its own (Data Protection, Scrub Tasks).

## 7. Back up offsite

Use one private Backblaze B2 bucket for both setups: TrueNAS writes to its `truenas/` folder and
Ubuntu's restic to `restic/`, so a switch never overwrites the other's backups.

Data Protection, Cloud Sync Tasks, Add one task per dataset (`documents`, `photos`, `appdata`):

- Credential: Backblaze B2, with an application key limited to that bucket
- Folder: `truenas/<dataset>`
- Direction: Push; Transfer mode: Copy (never deletes files in the bucket)
- Take a snapshot before each run, so files are captured at one point in time
- Remote encryption: on. Save the encryption password in a password manager; the backup cannot be
  read without it.
- Schedule: daily

Cloud Sync copies files rather than keeping restic-style snapshots. B2 keeps old versions of
overwritten files by default; add a lifecycle rule on the bucket (for example, delete old versions
after 90 days) to cap the cost. Test a restore every few months.

## 8. Set up alerts

TrueNAS already raises alerts for failing disks, degraded pools, scrub errors and failed tasks.
Send them to your phone with System, Alert Settings, Add an alert service:

- **ntfy:** ntfy.sh can publish email it receives, so an Email alert service sent to
  `ntfy-<your-topic>@ntfy.sh` lands in the ntfy app (this needs outgoing email set up under
  System, General Settings, Email). Check the ntfy docs for the current address format.
- Or use one of the built-in services (Telegram, Slack and others).

Disk SMART tests: depending on the release, TrueNAS runs them automatically or under Data
Protection, S.M.A.R.T. Tests. Schedule a short test daily and a long test monthly if it does not.

## 9. Add apps

Apps: on first visit, choose `tank` as the pool for apps. TrueNAS creates a hidden `ix-apps`
dataset for itself; leave it alone.

Apps are optional; install only the ones you want. Install each from this repo's compose file, not
from the app catalog. Catalog apps run as a different user and keep data in their own layout, so
their data would not carry over to Ubuntu. The [app table](ubuntu.md#apps) lists what each one does,
its port and what to do on the first visit.

1. Create the app's data folder, and any folders listed under `x-nas: folders` in its compose file,
   for example for Jellyfin:

   ```bash
   sudo mkdir -p /mnt/tank/appdata/jellyfin
   sudo mkdir -p /mnt/tank/media/movies /mnt/tank/media/shows /mnt/tank/media/music
   sudo chown root:nasusers /mnt/tank/media/movies /mnt/tank/media/shows /mnt/tank/media/music
   sudo chmod 2775 /mnt/tank/media/movies /mnt/tank/media/shows /mnt/tank/media/music
   ```

2. Discover Apps, the menu next to Custom App, Install via YAML.
3. Paste the app's `compose/<app>/compose.yml` with these replaced:

   | In the file | Replace with |
   |---|---|
   | `${APPDATA}` | `/mnt/tank/appdata/<app>` |
   | `${POOL}` | `/mnt/tank` |
   | `${TZ}` | your timezone, e.g. `America/Los_Angeles` |
   | `${NAS_HOST}`, `${NAS_IP}` | `nas.local` and the NAS's IP (Nextcloud only) |
   | `${DB_PASSWORD}` | the app's database password from your password manager (Immich, Nextcloud) |
   | `${ADMIN_PASSWORD}` | Nextcloud's first admin password |

   Use the same database password as in the Ubuntu vault: the database keeps it, so a switch only
   works if both sides match.

Skip Netdata: TrueNAS's Reporting page covers the same metrics.

## 10. Save the configuration

System, General Settings, Manage Configuration, Download File (include the password secret seed).
Keep it off the NAS. If you switch to Ubuntu and later come back, uploading this file restores
the users, shares and tasks in one step.
