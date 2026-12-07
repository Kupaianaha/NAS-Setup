# Getting started

## 1. Install the server

1. Install Ubuntu Server LTS on the boot drive (keep data drives untouched).
2. Create an admin user during install and enable OpenSSH.
3. From your workstation, copy your key: `ssh-copy-id admin@nas.local`.

!!! warning
    The `base` role disables SSH password login and only allows SSH from `nas_lan_cidr`.
    It refuses to run if the admin user has no `authorized_keys`.

## 2. Create the ZFS pool (manual, one time)

Pool creation erases the disks, so Ansible never does it. Use stable disk IDs, not `/dev/sdX`:

```bash
ls -l /dev/disk/by-id/
# Example: two-disk mirror
sudo zpool create -o ashift=12 tank mirror \
  /dev/disk/by-id/ata-DISK_A /dev/disk/by-id/ata-DISK_B
```

| Layout | Usable space | Survives |
|--------|--------------|----------|
| mirror (2 disks) | 50% | 1 disk failure |
| raidz1 (3+ disks) | N-1 disks | 1 disk failure |
| raidz2 (4+ disks) | N-2 disks | 2 disk failures |

## 3. Set up your workstation

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cd ansible
ansible-galaxy collection install -r requirements.yml
```

## 4. Configure

- `ansible/inventory.yml`: host address and admin user
- `ansible/group_vars/nas/main.yml`: LAN subnet, pool name, datasets, shares, stacks
- Secrets:

```bash
cp group_vars/nas/vault.yml.example group_vars/nas/vault.yml
$EDITOR group_vars/nas/vault.yml
ansible-vault encrypt group_vars/nas/vault.yml
```

## 5. Run

```bash
ansible-playbook site.yml --ask-vault-pass --ask-become-pass --check --diff  # dry run
ansible-playbook site.yml --ask-vault-pass --ask-become-pass
ansible-playbook site.yml --ask-vault-pass --ask-become-pass --tags samba  # one role
```

Some tasks depend on packages installed earlier in the run, so the very first `--check`
run on a fresh server can report failures that a real run would not hit.

## 6. Use it

- SMB: `smb://nas.local/media` (macOS) or `\\nas.local\media` (Windows)
- Linux: `sudo mount -t cifs //nas.local/media /mnt/media -o username=nasuser`
- Uptime Kuma: `http://nas.local:3001`
