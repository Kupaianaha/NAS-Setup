# Switching between TrueNAS and Ubuntu

All your data lives in the ZFS pool on the data disks, not on the boot drive. Switching means
installing the other OS on the boot SSD and importing the pool. Files, snapshots and app data come
across untouched; the OS, users, shares and schedules are rebuilt from this repo.

## What both setups share

The [TrueNAS checklist](truenas.md) and the [Ubuntu playbook](ubuntu.md) both follow these rules.
They are what make a switch lossless, so keep them when you change either setup.

| | Rule | Why |
|---|---|---|
| Pool | `tank`, created with `compatibility=openzfs-2.2`, no encryption | Both systems can import it; nothing needs a key |
| Datasets | `media`, `documents`, `photos`, `appdata`, with POSIX ACLs | Ubuntu cannot read the NFSv4 ACLs of TrueNAS's SMB preset |
| Paths | Mounted at `/tank/<dataset>` (TrueNAS shows `/mnt/tank/<dataset>`) | The same property on disk; TrueNAS only adds `/mnt` in front |
| Group | `nasusers`, GID 3000 | Files keep their group |
| Users | UIDs from 3000, the same on both, same passwords | Files keep their owner; devices stay signed in |
| Shares | One per dataset, named after it | `\\nas.local\media` keeps working |
| Network | Hostname `nas`, IP from a router reservation | Same address and `nas.local` on the same hardware |
| Apps | Installed from `compose/`, data in `appdata/<app>` | The same containers find the same data |
| App passwords | The same database passwords for Immich and Nextcloud | Their databases keep the password they were created with |
| Offsite | One B2 bucket: TrueNAS in `truenas/`, restic in `restic/` | A switch never overwrites the other's backups |

## Before any switch

1. Check the pool is healthy: `zpool status -x` should say `all pools are healthy`.
2. Run an offsite backup now and confirm it finished.
3. Take a snapshot of everything, as a safety net that costs nothing:
   `sudo zfs snapshot -r tank@before-switch`.
4. If you added users, note their names and UIDs; the other side needs the same ones.
5. When installing the new OS, select only the boot SSD. To be certain, unplug the data disks
   during the install and plug them back in afterwards.

## TrueNAS to Ubuntu

1. **Save the TrueNAS configuration** (System, General Settings, Manage Configuration, Download
   File), so you can come back later in one step.
2. **Export the pool:** Storage, Export/Disconnect. Leave **Destroy data** unchecked. This stops
   apps and shares and releases the disks. If TrueNAS no longer boots, skip this and add `-f` when
   importing.
3. **Install Ubuntu** on the boot SSD and follow [the Ubuntu guide](ubuntu.md) steps 1 to 4.
   In `ansible/inventory.yml`, list the same users with the same UIDs; in the vault, use the same
   Samba passwords.
4. **Import the pool** on the NAS:

   ```bash
   sudo apt install zfsutils-linux
   sudo zpool import tank        # add -f if it was not exported
   ```

5. **Run `make apply`.** It adopts the existing datasets and adds the shares,
   snapshots, apps, backups and alerts. Files already belong to the right users, so there is
   nothing to fix.
6. **Check:** open `smb://nas.local/media` from a device that was signed in before, and open each
   app to see its data.

## Ubuntu to TrueNAS

1. **Stop everything that writes to the pool, then export it** (on the NAS):

   ```bash
   sudo systemctl stop nas-backup.timer nas-backup-check.timer sanoid.timer smbd
   for stack in /opt/stacks/*; do sudo docker compose --project-directory "$stack" down; done
   sudo zpool export tank
   ```

2. **Install TrueNAS** on the boot SSD.
3. **Restore or rebuild the configuration:**
   - If you saved a TrueNAS configuration file before, upload it (System, General Settings,
     Manage Configuration, Upload File). After the reboot, check that `tank` is listed under
     Storage; if not, use Import Pool.
   - Otherwise, use Storage, Import Pool, select `tank`, then follow
     [the TrueNAS checklist](truenas.md) from step 4. Skip creating the pool and datasets, and the
     `mkdir` for app folders: they already exist.
4. **Check:** open `smb://nas.local/media` from a device that was signed in before, and open each
   app to see its data.

## After a switch

- **SSH warns that the host key changed.** That is expected with a new OS; clear the old key with
  `ssh-keygen -R 192.168.1.50` and `ssh-keygen -R nas.local`.
- **Old snapshots stay.** Each system only prunes its own snapshots, so the previous system's
  automatic ones (`@auto-...` from TrueNAS, `@autosnap_...` from sanoid) remain as history. Once
  the new schedule has a month of its own, delete them on the NAS:

  ```bash
  zfs list -H -t snapshot -o name | grep '@auto-'          # TrueNAS's (on Ubuntu)
  zfs list -H -t snapshot -o name | grep '@autosnap_'      # sanoid's (on TrueNAS)
  # Check the list, then destroy them, for example:
  zfs list -H -t snapshot -o name | grep '@auto-' | xargs -n1 sudo zfs destroy
  ```

  Remove `@before-switch` and any leftover `@restic-backup` snapshot the same way.
- **Old backups stay.** The previous system's folder in the B2 bucket is still readable. Keep it
  until the new system has a few weeks of backups, then delete that folder in the B2 web UI.
- **Netdata's history does not move.** Its metrics live outside the pool, and TrueNAS has its own.

If a file shows an unknown owner after a switch (for example, a user created on one side without
the matching UID), give it back to the share group:

```bash
sudo chgrp -R nasusers /tank/media /tank/documents /tank/photos      # /mnt/tank/... on TrueNAS
sudo chmod -R g+rwX /tank/media /tank/documents /tank/photos
```
