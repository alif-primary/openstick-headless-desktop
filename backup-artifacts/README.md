# Kernel-Level Backup Artifacts

The full raw eMMC image (~3.6 GiB raw, gzip-compressed ~1.3–1.8 GiB) is **too large for GitHub** and is kept locally on the owner's PC. This directory holds extracted text/small binary artifacts from `artifacts.tar.gz` produced by the backup procedure in `docs/05-backup-and-recovery.md`.

## What the backup contains

| Artifact | Description |
|---|---|
| `partition-table.sfdisk` | Full GPT partition layout of `/dev/mmcblk0` (14 partitions) |
| `gpt-first-34.bin`, `gpt-backup.bin` | Primary GPT header + partition array backup |
| `mmcblk0boot0.bin`, `mmcblk0boot1.bin` | eMMC boot partitions (4 MiB each) |
| `boot.tar.gz` | `/boot` contents: `vmlinuz` (6.9 MiB), `dtbs/qcom/*`, `extlinux/` |
| `kernel-config.gz` | `/proc/config.gz` — running kernel `.config` |
| `active.dtb` | `/sys/firmware/fdt` — active flattened device tree |
| `blkid.txt`, `lsblk.txt`, `uname.txt` | Block device IDs, layout, kernel version |
| `dpkg-selections.txt` | Installed package list (exact versions) |
| `nm-connections.txt` | NetworkManager profiles (contains credentials — keep private) |
| `systemd-units/`, `usr-local-bin/`, `usr-local-lib/` | Custom services and helper scripts |
| `user-config/`, `user-desktop/` | Openbox, tint2, PCManFM, GTK, TigerVNC configs and desktop launchers |
| `mmcblk0-full.raw.gz` + `sha256.txt` | Full block-level eMMC image (local only, **never commit**) |

## Restore

See `docs/05-backup-and-recovery.md` for exact `dd` and EDL restore commands. If you are preparing to modify the kernel/device tree for cooling or overclocking, take a fresh backup immediately before each change and keep the SHA-256 checksum.
