# 05 — Backup and recovery

Before any further experiments (kernel/DT overclock, cooling, power tuning) a
**kernel-level backup** of the working OpenStick Debian system was taken. It
consists of a full live block-level eMMC image (stored locally, too big for
GitHub) plus small artifacts (in this repo under `backup-artifacts/` once you
extract them).

On this device `mmcblk0` is 3.6 GiB (`7634944` sectors × 512 B).

---

## 1. What is backed up

| Item | Where | Size | Purpose |
|------|-------|------|---------|
| `mmcblk0-full.raw.gz` | local backup folder only | ~full 3.6 GiB eMMC, gzip -1 | Crash-consistent full disk image (all 14 partitions + GPT) |
| `sha256.txt` | local backup folder | 1 line | SHA-256 of `mmcblk0-full.raw.gz` |
| `artifacts.tar.gz` | local backup folder → extract to `backup-artifacts/` | ~15.4 MiB (16,167,674 bytes) | Boot-critical + system + config artifacts (see below) |

### Contents of `artifacts.tar.gz`

| Path | Content |
|------|---------|
| `partition-table.sfdisk` | `sfdisk -d /dev/mmcblk0` (all 14 partitions, offsets, sizes, names) |
| `gpt-first-34.bin` | First 34 sectors (GPT header + primary partition entries, 17,408 bytes) |
| `mmcblk0boot0.bin`, `mmcblk0boot1.bin` | Boot partitions (4 MiB each) |
| `boot.tar.gz` | Full `/boot` partition: `vmlinuz`, dtbs, `extlinux/` |
| `kernel-config.gz` | `/proc/config.gz` (running kernel config) |
| `active.dtb` | `/sys/firmware/fdt` (live device tree blob, 50,713 bytes) |
| `blkid.txt`, `lsblk.txt`, `uname.txt` | Disk/UUID/layout/kernel info |
| `dpkg-selections.txt` | All installed packages (`dpkg --get-selections`) |
| `nm-connections.txt` | NetworkManager connections (`nmcli -s connection show`) |
| `systemd-units/` | `/etc/systemd/system` (vncserver-openstick, novnc, wifi-watchdog, usb-leds, cpu-perf, ...) |
| `usr-local-bin/` | `/usr/local/bin` (`wifi-manager`, `lte-manager`, `gpio-manager`, `cpu-mode`, `led-mode`, `led`, `led-test`, `play-doom`, `play-gta`, `aichat`) |
| `usr-local-lib/` | `/usr/local/lib` (`wifi_manager.py`, `gpio_manager.py`, `wifi-watchdog.sh`, `led-config.sh`, ...) |
| `user-config/` | `/home/user/.config` (openbox, tint2, pcmanfm, gtk-3.0, tigervnc, lxterminal, stella, netsurf, yad.conf, ...) |
| `user-desktop/` | `/home/user/Desktop` (all `.desktop` launchers) |

> **No binary artifacts are committed in this repo yet.** The owner extracts
> `artifacts.tar.gz` into `backup-artifacts/` (see
> [backup-artifacts/README.md](../backup-artifacts/README.md)). The full
> compressed image `mmcblk0-full.raw.gz` is kept locally and must **not** be
> pushed to GitHub (size).

---

## 2. Full live block-level image over SSH (crash-consistent baseline)

The stick was running, so the image is a **crash-consistent** snapshot: it was
taken live while the desktop was up, not from a quiesced system. That is fine for
recovery — on restore, ext4 journals replay and any in-flight changes are
recovered or lost, but the filesystem remains consistent enough to boot.

On the stick the dump command is simply:

```bash
sudo dd if=/dev/mmcblk0 bs=4M status=none | gzip -1 -c
```

The exact streaming script used on the Windows PC (`do_backup.py`, Python +
paramiko): it opens an SSH command channel, reads stdout in 1 MiB chunks,
writes `mmcblk0-full.raw.gz` while computing SHA-256, and reports progress:

```python
import time, hashlib, paramiko

OUT = r'<local backup folder>'
c = paramiko.SSHClient()
c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
c.connect('192.168.5.1', username='user', password='1', timeout=30)

t0 = time.time()
cmd = 'sudo dd if=/dev/mmcblk0 bs=4M status=none | gzip -1 -c'
i, o, e = c.exec_command(cmd, timeout=7200)
dest = OUT + r'\mmcblk0-full.raw.gz'
h = hashlib.sha256()
total = 0
with open(dest, 'wb') as f:
    while True:
        chunk = o.read(1024 * 1024)
        if not chunk:
            break
        f.write(chunk); h.update(chunk); total += len(chunk)
rc = i.channel.recv_exit_status()
print('rc=%d compressed=%.1f MB elapsed=%.1f min sha256=%s' %
      (rc, total / 1048576, (time.time() - t0) / 60, h.hexdigest()))
open(OUT + r'\sha256.txt', 'w').write(h.hexdigest() + '  mmcblk0-full.raw.gz\n')
c.close()
```

Notes:

- **Do not** use Windows PowerShell `>` redirection for a binary SSH stream
  (text-mode re-encoding corrupts the bytes). Stream via Python/paramiko as
  above, or run it from `cmd.exe`/WSL/Git Bash
  (`ssh user@192.168.5.1 "sudo dd if=/dev/mmcblk0 bs=4M status=none | gzip -1 -c" > mmcblk0-full.raw.gz`).
- `gzip -1 -c` keeps compression fast (the A53 cores are slow, eMMC is slower).
  The dump takes a long time; the SSH channel timeout should be large (7200 s
  used above) and avoid other heavy I/O on the stick while it runs.
- The image is ~3.6 GiB uncompressed; the gzip size is smaller but still large.
- `sha256.txt` holds `<hash>  mmcblk0-full.raw.gz` (sha256sum format). Verify:

```bash
sha256sum -c sha256.txt                     # Linux / WSL / Git Bash
certutil -hashfile mmcblk0-full.raw.gz SHA256   # Windows cmd
Get-FileHash mmcblk0-full.raw.gz -Algorithm SHA256   # PowerShell
```

---

## 3. Collecting the small artifacts

These commands were run on the stick (grouped into a staging dir `/tmp/osbk`,
tarred, then fetched via SFTP):

```bash
set -e
mkdir -p /tmp/osbk
cd /tmp/osbk

# partition table + GPT
sudo sfdisk -d /dev/mmcblk0 > partition-table.sfdisk 2>/dev/null \
  || sudo sgdisk -b gpt-backup.bin /dev/mmcblk0
sudo dd if=/dev/mmcblk0 of=gpt-first-34.bin bs=512 count=34 status=none

# eMMC boot partitions
sudo dd if=/dev/mmcblk0boot0 of=mmcblk0boot0.bin bs=1M status=none
sudo dd if=/dev/mmcblk0boot1 of=mmcblk0boot1.bin bs=1M status=none

# boot partition (vmlinuz + dtbs + extlinux)
sudo tar czf boot.tar.gz -C /boot .

# kernel / DT
sudo cp /proc/config.gz kernel-config.gz
sudo cp /sys/firmware/fdt active.dtb

# system state
sudo blkid > blkid.txt
lsblk -o NAME,SIZE,TYPE,FSTYPE,MOUNTPOINT,UUID > lsblk.txt
uname -a > uname.txt
sudo dpkg --get-selections > dpkg-selections.txt
sudo nmcli -s connection show > nm-connections.txt

# units and scripts
sudo cp -a /etc/systemd/system systemd-units
sudo cp -a /usr/local/bin usr-local-bin
sudo cp -a /usr/local/lib usr-local-lib

# user config and desktop
cp -a /home/user/.config user-config
cp -a /home/user/Desktop user-desktop

# pack
sudo tar czf /tmp/osbk/artifacts.tar.gz -C /tmp/osbk .
ls -lh /tmp/osbk/artifacts.tar.gz
```

Then download over SFTP (`sftp user@192.168.5.1` → `get /tmp/osbk/artifacts.tar.gz`)
or `scp user@192.168.5.1:/tmp/osbk/artifacts.tar.gz .`.

Fresh install with internet works fine over the USB link as long as the clock is
set (see [docs/06-lessons-and-gotchas.md](06-lessons-and-gotchas.md)).

---

## 4. EDL offline full dump procedure (no running OS needed)

If the stick will not boot (or before flashing), the whole eMMC can be dumped in
EDL mode from a Windows PC with `bkerler/edl` (install: see
[docs/01-flashing-debian.md](01-flashing-debian.md)).

1. Enter EDL: hold the reset pinhole while plugging USB → `05C6:9008` (WinUSB via Zadig).
2. Dump the raw eMMC. The documented command for this setup is:

   ```bat
   edl r full_emmc.bin 0x0 7634944
   ```

   **Caveat:** syntax of raw-sector reads varies between `bkerler/edl` versions
   (`r` is the partition-read command: `edl r <partition> <file>`; the raw form
   shown above is what was documented for this setup, and `7634944` is the total
   sector count of `mmcblk0`). Check `edl --help` / `edl r --help` if your
   version rejects it and use its raw-read subcommand with start `0x0` and
   `7634944` sectors. Verify the result is exactly **3,909,087,232 bytes**
   (7634944 × 512).
3. Safer/alternate: list partitions with `edl rl dumps` (or `edl printgpt`) and
   dump each partition by name (`edl r boot boot.img`, `edl r rootfs rootfs.img`, …),
   e.g. the calibration partitions `modemst1 modemst2 fsg fsc persist sec modem
   aboot boot` (see [docs/01-flashing-debian.md](01-flashing-debian.md)).
4. After a dump, if the stick needs to boot again: unplug/replug (a physical
   power cycle) — an EDL reset may hit
   `Sector size in XML 4096 does not match disk sector size 512`.
5. Put the EDL dump in your local backup folder alongside `sha256.txt` and
   verify its hash.

---

## 5. Restore procedures

Pick the smallest restore that fixes the problem.

### 5.1 Restore the full eMMC image offline via EDL (PC, stick in 9008)

Use this if the stick no longer boots, or to roll back kernel/DT experiments.

On a Linux PC / WSL:

```bash
gzip -dc mmcblk0-full.raw.gz > mmcblk0-full.raw
ls -l mmcblk0-full.raw        # expect 3,909,087,232 bytes
sha256sum mmcblk0-full.raw    # optional: compare against hash of the .gz
```

Then put the stick in EDL (`05C6:9008`) and write the raw image from sector 0
with `bkerler/edl` (raw-write subcommand; exact name depends on your `edl`
version — confirm with `edl --help`). Conceptually:

```bat
:: write raw image back to eMMC starting at sector 0 (version-dependent syntax)
edl w ... mmcblk0-full.raw
```

> **Alternative (recommended) full-restore path:** re-run the **OpenStick
> 1-Click installer** (see [docs/01-flashing-debian.md](01-flashing-debian.md))
> to get a clean OpenStick Debian 13, then reapply your scripts/config from
> `artifacts.tar.gz` and the docs in this repo. That path is fully documented
> and does not depend on raw-write CLI syntax.

After any full write, **physically unplug and replug** the stick (power cycle),
then verify with SSH.

### 5.2 Restore single partitions while the stick is booted (USB / SSH)

For small fixes you can restore individual pieces from the artifacts on the
running system:

```bash
# 1) /boot files (vmlinuz, dtbs, extlinux) — non-destructive file-level restore
sudo tar xzf boot.tar.gz -C /boot
sync

# 2) /boot partition as a block image (only if you have a partition dump, not the whole disk)
#    unmount first:
sudo umount /boot
sudo dd if=/path/to/boot-partition.img of=/dev/mmcblk0p13 bs=4M conv=fsync status=progress
sudo mount /boot

# 3) eMMC boot partitions (root required)
echo 0 | sudo tee /sys/block/mmcblk0boot0/force_ro
sudo dd if=mmcblk0boot0.bin of=/dev/mmcblk0boot0 bs=1M conv=fsync status=progress
echo 1 | sudo tee /sys/block/mmcblk0boot0/force_ro
sudo dd if=mmcblk0boot1.bin of=/dev/mmcblk0boot1 bs=1M conv=fsync status=progress

# 4) user configuration, launchers, units, scripts
sudo cp -a usr-local-bin/. /usr/local/bin/
sudo cp -a usr-local-lib/. /usr/local/lib/
sudo cp -a systemd-units/. /etc/systemd/system/
sudo systemctl daemon-reload
cp -a user-config/. /home/user/.config/
cp -a user-desktop/. /home/user/Desktop/
chown -R user:user /home/user/.config /home/user/Desktop
```

**Do not** `dd` the full disk image over `/dev/mmcblk0` from the running stick —
you would overwrite the mounted root filesystem mid-write. Full-disk restore is
an offline operation (EDL / 1-Click installer).

If you need a single partition from the **full image** on a Linux PC, loop-mount
it read-only and copy the partition out:

```bash
sudo losetup -r -P /dev/loop0 mmcblk0-full.raw
sudo dd if=/dev/loop0p13 of=boot-partition.img bs=4M status=progress
# ... or copy files directly:
mkdir -p /mnt/boot && sudo mount -o ro /dev/loop0p13 /mnt/boot
```

### 5.3 Restore stock HiMI Android

Use the stock backup taken before flashing (see
[docs/01-flashing-debian.md](01-flashing-debian.md)):

```bat
:: in EDL mode with the PC PnP device at 05C6:9008
edl w boot boot.bin
edl w aboot aboot.bin
edl w modem modem.bin
edl w sec sec.bin
edl w persist persist.bin
edl w fsc fsc.bin
edl w fsg fsg.bin
edl w modemst2 modemst2.bin
edl w modemst1 modemst1.bin
```

or write back the full stock raw image (`full_emmc.bin`) the same way as in 5.1.
Restoring the calibration partitions (`modemst1/2`, `fsg`, `fsc`, `persist`, `sec`,
`modem`) matters for LTE.

### 5.4 Network / config restore

```bash
# NetworkManager profiles from the backup listing (or recreate manually):
sudo nmcli con show
# openbox/tint2/pcmanfm/VNC configs:
#   artifacts user-config/ -> /home/user/.config/
# service units:
#   artifacts systemd-units/ -> /etc/systemd/system/ ; sudo systemctl daemon-reload
#   sudo systemctl enable --now vncserver-openstick novnc wifi-watchdog usb-gadget usb-leds cpu-perf
```

---

## 6. Verify after restore

```bash
uname -a                          # 6.6.0-msm8916 ... aarch64
free -m                           # ~317 MiB RAM, ~670 MiB swap
zramctl; swapon --show
systemctl is-active vncserver-openstick novnc wifi-watchdog usb-gadget usb-leds cpu-perf
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1:6080/vnc.html   # 200
ip -4 addr show usb1              # 192.168.5.1
lsblk
df -h /
# desktop reachable at http://192.168.5.1:6080/vnc.html  (password [YOUR_VNC_PASSWORD])
```

Backup of the final, clean state was taken **before** any planned overclock /
cooling experiments — see [docs/04-gpio-and-cpu.md](04-gpio-and-cpu.md) FUTURE WORK.

## Actual backup taken on 2026-12-24 (before cooling / power-management / overclock work)

- Full raw eMMC image: `mmcblk0-full.raw.gz` — **1,021,142,948 bytes (973.8 MiB compressed)** from `sudo dd if=/dev/mmcblk0 bs=4M status=none | gzip -1 -c`, streamed over USB RNDIS SSH.
- SHA-256: `38837347114648478e8989b2db2225e0056e34c908f3a2dfd4a0cde6e78688cd`
- Kernel artifacts: `artifacts.tar.gz` — **16,167,674 bytes**, 148 entries (GPT, `mmcblk0boot0/1`, `/boot`, `/proc/config.gz`, `/sys/firmware/fdt`, dpkg selections, NM profiles, systemd units, desktop configs).
- Stored locally at `[YOUR_BACKUP_DIR]` (outside this repo — too large for GitHub).
- Kernel at backup time: `6.6.0-msm8916 #6 SMP PREEMPT Thu May 30 14:30:02 UTC 2024 aarch64`.
- Verify anytime with `sha256sum -c sha256.txt`.
