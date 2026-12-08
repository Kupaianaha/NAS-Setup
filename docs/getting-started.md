# Getting started

## 1. Install the server

1. Install Ubuntu Server 24.04 or 26.04 LTS on the boot drive (leave the data drives alone).
2. Create an admin user during install and enable OpenSSH.
3. Give the NAS a fixed IP address, for example with a DHCP reservation in your router.
   These docs use `192.168.1.50`; replace it with yours. After the first `nasctl apply` the NAS
   is also reachable as `<hostname>.local`.
4. Copy your SSH key to it (run `ssh-keygen` first if you have none):
   `ssh-copy-id admin@192.168.1.50`. Do this even when running nasctl on the NAS itself.

!!! warning
    The firewall only allows SSH from `lan_cidr`. Unless `ssh_password_auth = true`, the `base`
    role also turns off SSH password login; it refuses to do so if the admin user has no
    `authorized_keys`, so you cannot lock yourself out.

## 2. Install nasctl

Pick where to run it. Both use the same steps.

- **From a workstation** (over SSH): clone the repo on your laptop.
- **On the NAS itself**: clone the repo on the NAS and add `--local` to `plan`, `apply` and
  `create-pool`.

Requires git and Python 3.12 or newer (Ubuntu 24.04 and later ship it).

```bash
git clone https://github.com/Kupaianaha/NAS-Setup.git && cd NAS-Setup
./bootstrap.sh
source .venv/bin/activate
```

## 3. Describe the NAS

```bash
nasctl init        # copies nas.example.toml to nas.toml
$EDITOR nas.toml
nasctl validate
```

Every option is in the file, with optional ones commented out at their defaults. Editors with
TOML schema support (e.g. VS Code with Even Better TOML) autocomplete and check it against
`nas.schema.json`.

Find stable disk names with `ls -l /dev/disk/by-id/` on the NAS (use the whole-disk entries,
not `-part1`). Pick a layout:

| Layout | Disks | Usable space | Survives |
|--------|-------|--------------|----------|
| single | 1 | 100% | nothing |
| mirror | 2+ | one disk | all but one disk |
| raidz1 | 3+ | N-1 disks | 1 disk failure |
| raidz2 | 4+ | N-2 disks | 2 disk failures |
| raidz3 | 5+ | N-3 disks | 3 disk failures |

## 4. Add secrets

```bash
nasctl secrets edit
```

The first time, this creates `ansible/group_vars/nas/vault.yml` with exactly the entries your
config needs, asks for a vault password, and opens it in your editor. Replace every `change-me`.
`nasctl secrets template` prints the entries again after you enable more features.

!!! note
    Samba passwords from the vault are only used when an account is first created. To change
    one later, run `sudo smbpasswd nasuser` on the NAS and update the vault to match.

### Offsite backups

1. Create a private Backblaze B2 bucket and an application key limited to that bucket
   (any restic backend works; set `[backup] repository` to match).
2. In the vault, put the key ID in `vault_restic_env.AWS_ACCESS_KEY_ID`, the application key
   in `AWS_SECRET_ACCESS_KEY`, and a strong `vault_restic_password`.
3. Save the restic password in a password manager as well. If the NAS dies, the backups
   cannot be decrypted without it.
4. Choose what goes offsite with `backup = true` on each dataset.
5. Optional: set `healthcheck_url` under `[backup]` to a [healthchecks.io](https://healthchecks.io)
   check so you hear about backups that fail or stop running.

### Alerts

1. Install the [ntfy](https://ntfy.sh) app on your phone and subscribe to a topic with a long,
   random name (anyone who knows the name can read it). Or self-host ntfy and use a token.
2. Set `vault_ntfy_url` (and `vault_ntfy_token` if needed) in the vault.
3. The first run sends a test alert; if it never arrives, check `journalctl -t nas-notify`.

## 5. Create the pool

Skip this if the pool already exists.

1. Set `create = true` under `[storage]`.
2. Run `nasctl create-pool -K` (add `--local` on the NAS).

It lists the disks, asks you to type the pool name, and then the server checks that every disk
is present and blank. A disk with partitions or any filesystem, RAID or ZFS signature stops the
run before anything is written.

## 6. Run

```bash
nasctl plan -K                  # dry run: show what would change
nasctl apply -K                 # configure the NAS
nasctl apply -K --tags samba    # one part only; any ansible-playbook option works
```

`-K` asks for the admin user's sudo password; leave it out if sudo needs none. nasctl asks for
the vault password whenever the vault exists.
The first `plan` on a fresh server can report failures a real run would not hit, because some
checks depend on packages that `apply` installs first.

## 7. Use it

The NAS advertises itself as `<hostname>.local` over mDNS (Avahi), and its shares appear in
the macOS Finder sidebar. macOS, Windows 10+ and most Linux desktops resolve `.local` names; if
yours does not, use the IP instead.

- SMB: `smb://nas.local/media` (macOS) or `\\nas.local\media` (Windows)
- Linux: `sudo mount -t cifs //nas.local/media /mnt/media -o username=nasuser`
- Uptime Kuma: `http://nas.local:3001`
- Netdata (live metrics): `http://nas.local:19999`

## 8. Backups and restores

The playbook creates the restic repository on first run, then a timer backs up daily and
another verifies a sample of the repository weekly.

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

!!! tip
    For recent mistakes, local ZFS snapshots are faster: browse
    `/tank/documents/.zfs/snapshot/` and copy the file back. Use restic when the pool is gone.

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
