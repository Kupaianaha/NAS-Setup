# TrueNAS SCALE (primary)

A checklist for setting up TrueNAS SCALE with the same layout as the [Ubuntu playbook](ubuntu.md):
one ZFS pool, the same datasets and share user, the same apps, offsite backups and phone alerts.
Keeping the two in step means you can [switch to Ubuntu](#switching-to-ubuntu) later by importing
the pool, without copying any data.

> **Note:** recent releases are named TrueNAS Community Edition. Menu locations below match recent
> versions but move between releases; if one is not where this says, search the TrueNAS
> documentation for the setting's name.

## 1. Install

- TrueNAS takes a whole boot drive: use a small SSD, separate from the data disks.
- Plan on at least 8 GB of RAM.
- Install from the ISO, set the admin password, then open the web UI at the address the console
  shows. Reserve that IP in your router.
- Set the hostname to `nas` (Network, Global Configuration) and your timezone (System, General
  Settings).

## 2. Create the pool

Storage, Create Pool:

- Name: `tank`
- Layout: RAIDZ2 for 4+ disks, or Mirror for 2 (see the
  [layout table](ubuntu.md#3-describe-the-nas))
- Data disks: all of them

> **Warning:** when TrueNAS offers to **upgrade the pool** after an update, check first that the
> Ubuntu release you would fall back to supports the new ZFS features. An upgraded pool cannot be
> imported by an older ZFS, which would block a switch.

## 3. Create the datasets

Add four datasets under `tank`: `media`, `documents`, `photos` and `appdata`.

- Set the ACL type to **POSIX** (the Generic preset) instead of NFSv4 (the SMB preset). Ubuntu
  only understands POSIX ACLs, so this keeps permissions readable after a switch. SMB shares work
  on POSIX datasets.
- Optional: set the record size of `media` to 1M; large records suit big files.

## 4. Add the user and shares

1. Credentials, Users, Add: create `nasuser` with SMB access enabled.
2. Give `nasuser` write access to `media`, `documents` and `photos` (each dataset's permissions).
3. Shares, Windows (SMB) Shares, Add: one share per dataset, named after it.

Connect with `smb://nas.local/media` (macOS) or `\\nas.local\media` (Windows). TrueNAS advertises
`nas.local` over mDNS.

## 5. Schedule snapshots

Data Protection, Periodic Snapshot Tasks. Match the Ubuntu setup's retention for `documents`,
`photos` and `appdata` (skip `media`):

| Schedule | Keep for |
|----------|----------|
| Hourly | 1 day |
| Daily | 30 days |
| Monthly | 6 months |

TrueNAS schedules pool scrubs on its own (Data Protection, Scrub Tasks).

## 6. Back up offsite

Data Protection, Cloud Sync Tasks, Add one task per dataset (`documents`, `photos`, `appdata`):

- Credential: Backblaze B2, with an application key limited to one private bucket
- Direction: Push; Transfer mode: Copy (never deletes files in the bucket)
- Take a snapshot before each run, so files are captured at one point in time
- Remote encryption: on. Save the encryption password in a password manager; the backup cannot be
  read without it.
- Schedule: daily

Cloud Sync copies files rather than keeping restic-style snapshots. B2 keeps old versions of
overwritten files by default; add a lifecycle rule on the bucket (for example, delete old versions
after 90 days) to cap the cost. Test a restore every few months.

## 7. Set up alerts

TrueNAS already raises alerts for failing disks, degraded pools, scrub errors and failed tasks.
Send them to your phone with System, Alert Settings, Add an alert service:

- **ntfy:** ntfy.sh can publish email it receives, so an Email alert service sent to
  `ntfy-<your-topic>@ntfy.sh` lands in the ntfy app (this needs outgoing email set up under
  System, General Settings, Email). Check the ntfy docs for the current address format.
- Or use one of the built-in services (Telegram, Slack and others).

Disk SMART tests: depending on the release, TrueNAS runs them automatically or under Data
Protection, S.M.A.R.T. Tests. Schedule a short test daily and a long test monthly if it does not.

## 8. Add apps

Apps: on first visit, choose `tank` as the pool for apps.

- **Netdata:** not needed. TrueNAS's Reporting page covers the same metrics.
- **Uptime Kuma:** install it from the app catalog, or reuse this repo's compose file with
  Discover Apps, the menu next to Custom App, Install via YAML. Paste
  [`compose/uptime-kuma/compose.yml`](../compose/uptime-kuma/compose.yml) with `${APPDATA}`
  replaced by `/mnt/tank/appdata/uptime-kuma` and `${TZ}` by your timezone, and create that folder
  first. TrueNAS mounts pools under `/mnt`.

Keep app data in `appdata/<app>` so it is snapshotted, backed up, and found by the Ubuntu playbook
after a switch.

## Switching to Ubuntu

The pool, datasets and app data carry over; the OS, users, shares and backup jobs are rebuilt by
the playbook.

1. **Record your setup:** dataset names, share users and apps. They go into
   `ansible/inventory.yml`.
2. **Export the pool:** Storage, Export/Disconnect. Leave **Destroy data** unchecked. If the
   TrueNAS install is already gone, skip this and add `-f` when importing.
3. **Install Ubuntu** on the boot drive and follow [the Ubuntu guide](ubuntu.md) steps 1 to 4.
4. **Import the pool** on the NAS:

   ```bash
   sudo apt install zfsutils-linux
   sudo zpool import tank        # add -f if it was not exported
   ```

   If ZFS refuses because of unsupported features, the pool is newer than Ubuntu's ZFS; use a newer
   Ubuntu release. Datasets mount at `/tank/...` (TrueNAS showed `/mnt/tank/...` only because it
   imports pools under `/mnt`).
5. **Run `make apply`.** It adopts the existing datasets and adds shares, snapshots, apps, backups
   and alerts. It also sets the playbook's ZFS defaults on them (`compression=lz4`, `atime=off`,
   `xattr=sa`, `acltype=posixacl`).
6. **Fix file ownership:** TrueNAS user IDs start at 3000 and Ubuntu's at 1000, so files belong to
   an unknown user. Hand them to the share group:

   ```bash
   sudo chgrp -R nasusers /tank/media /tank/documents /tank/photos
   sudo chmod -R g+rwX /tank/media /tank/documents /tank/photos
   ```

   App folders under `/tank/appdata` may need the owner each app's container expects.
7. **Start fresh offsite backups:** restic cannot read Cloud Sync's copies. Point
   `nas_backup_repository` at a new bucket, and keep the old one until restic has a few weeks of
   history.
