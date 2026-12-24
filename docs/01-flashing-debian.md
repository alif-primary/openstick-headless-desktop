# 01 — Flashing OpenStick Debian 13 from stock HiMI Android

This page documents the exact Windows procedure used to take a stock HiMI Android
OpenStick (HMUF02) dongle and flash **OpenStick Debian 13 (trixie)** with the
OpenStick 1-Click installer v0.0.7 over EDL (Qualcomm Emergency Download mode).

> **Read [docs/06-lessons-and-gotchas.md](06-lessons-and-gotchas.md) first.**
> EDL is picky: the USB mode can only be entered with the physical reset pinhole,
> and a failed EDL reset can only be cleared with a physical power cycle.

---

## 1. What you need

- The OpenStick (Qualcomm MSM8916 / HMUF02 "UFI / HiMI" 4G LTE USB dongle).
- A Windows PC with a free USB port (USB 2.0 hub/port works best; avoid flaky hubs).
- A SIM ejector pin / paperclip for the **reset pinhole** on the stick.
- Python 3 on Windows (for `bkerler/edl`).
- [Zadig](https://zadig.akeo.ie/) for the WinUSB driver.
- The **OpenStick 1-Click installer v0.0.7** with the staged image
  `dist/openstick-hmuf02-linux.zip`.
- Plenty of free disk space for the stock backup (`full_emmc.bin` is ~3.6 GB).

---

## 2. Enter EDL mode (9008)

EDL mode is entered **physically** — there is no software command from Windows
side for a stock stick:

1. Unplug the stick from USB.
2. Press and **hold** the reset pinhole button with the pin/paperclip.
3. While holding the button, **plug the stick into the PC's USB port**.
4. Keep holding for a couple of seconds, then release.

The device now enumerates as **Qualcomm HS-USB QDLoader 9008** with USB ID
**`05C6:9008`**. Check it in Device Manager (under "Ports (COM & LPT)" or as an
unknown device) or in PowerShell:

```powershell
Get-PnpDevice | Where-Object { $_.InstanceId -match 'VID_05C6&PID_9008' } |
  Format-Table Status, Class, FriendlyName, InstanceId -AutoSize
```

If the stick instead shows up as the Android/ADB gadget or as a network adapter,
it booted into the old OS — unplug, and repeat the hold-while-plug sequence.

---

## 3. Install the WinUSB driver with Zadig

EDL tools on Windows need WinUSB bound to the 9008 interface.

1. Open **Zadig** (run as Administrator).
2. Menu → **Options** → check **List All Devices**.
3. Select **Qualcomm HS-USB QDLoader 9008 (Interface 0)** / `05C6:9008` from the dropdown.
4. Set the target driver to **WinUSB** (not libusb-win32 / libusbK).
5. Click **Replace Driver** and wait for installation to finish.
6. Re-check that the device is still in EDL mode (it stays in 9008).

> If the device disappears or errors during the reset/switch, unplug it, wait a
> few seconds and re-enter EDL with the pinhole hold. A reboot attempt from EDL on
> this stick can produce `Sector size in XML 4096 does not match disk sector size
> 512` — that is an EDL reset quirk, not a flash error. **Power-cycle physically**
> (unplug/replug the stick) and try again; see doc 06.

---

## 4. Install `bkerler/edl`

The `bkerler/edl` tool is used by the installer and for backups. On this Windows
PC it was installed with `--no-build-isolation` (the default isolated PEP 517
build environment failed):

```powershell
git clone https://github.com/bkerler/edl
cd edl
python -m pip install --no-build-isolation .
```

Notes from the actual setup:

- The entry point `edl.exe` is created in Python's **`Scripts` directory**
  (e.g. `[YOUR_PC_USERPROFILE]\Tools\Python311\Scripts\edl.exe` on this PC).
- That **global `Scripts` directory must be on `PATH`** so the 1-Click installer
  (and any `cmd`/PowerShell you open) can find `edl.exe`.
- `edl` ships/locates Qualcomm Firehose loader files in its `Loaders/` directory;
  keep the cloned repo intact and verify with `edl --help`.
- Verify EDL communication with the stick in 9008:

```powershell
edl rl dumps
```

(If you get a USB/timeout error: re-check Zadig WinUSB, re-enter EDL, or unplug/replug.)

---

## 5. Back up the stock device FIRST (strongly recommended)

Before overwriting anything, dump the stock eMMC and the **calibration / identity
partitions**. The calibration partitions contain per-device modem/RF data; losing
them can make LTE stop working permanently.

Create a folder, e.g. `stock-backup\`, and from **cmd.exe** (or PowerShell with the
stick still in EDL 9008) run:

```bat
mkdir stock-backup
cd stock-backup

:: list partitions (names/sizes) to confirm what is present
edl rl dumps

:: full raw eMMC dump (about 3.6 GB uncompressed — takes a while)
edl r full_emmc.bin 0x0 7634944

:: calibration and boot-critical partitions
edl r modemst1  modemst1.bin
edl r modemst2  modemst2.bin
edl r fsg       fsg.bin
edl r fsc       fsc.bin
edl r persist   persist.bin
edl r sec       sec.bin
edl r modem     modem.bin
edl r aboot     aboot.bin
edl r boot      boot.bin
```

Caveats:

- The raw full-dump command syntax above (`edl r <file> <start> <sectors>`) follows
  what was documented for this setup; `bkerler/edl` versions differ slightly in
  raw-read options, so check `edl --help` if your version rejects it (some builds
  use a different subcommand). The backup is valid only if the output file size is
  ≈ 3.6 GiB (7634944 sectors × 512 bytes).
- If you only ever flash with the 1-Click installer, `full_emmc.bin` is your
  "go back to stock" safety net, and the named partition dumps protect LTE
  calibration.
- Keep the backup folder **outside** this repo (it is way too large for GitHub).
- Verify sizes are non-zero and compare a second run of a small partition if
  you want confidence.

A full raw dump can also be taken later from a running Debian system (no EDL
needed) via `dd` — see [docs/05-backup-and-recovery.md](05-backup-and-recovery.md).

---

## 6. Flash with the OpenStick 1-Click installer v0.0.7

The only flash method that worked was the **1-Click raw-image flash**. The
installer flashes the complete partition layout and raw images from a staged zip.

### 6.1 Stage the image

In the installer folder, create/verify `dist\` and put the image there:

```
<installer>\dist\openstick-hmuf02-linux.zip
```

The installer looks for `dist/openstick-hmuf02-linux.zip` (HMUF02 = this board).
Do not rename the file.

### 6.2 Make sure `edl.exe` is on PATH

Open a new `cmd.exe` and confirm:

```bat
where edl
```

It must print the global Python `Scripts\edl.exe` path (see step 4). If it does
not, add that Scripts directory to the system PATH (or `set PATH=%PATH%;<Scripts>`
in the same cmd window) and reopen cmd.

### 6.3 Put the stick in EDL mode again

Repeat the pinhole-hold-while-plugging procedure from step 2 so the stick is in
`05C6:9008` before starting the installer. The installer detects the 9008 device.

### 6.4 Feed the interactive answers via a cmd redirect

The installer asks several yes/no and path questions. **Do not answer them through
a PowerShell pipeline** (`echo y | ...`) — PowerShell mangles the `y` input and the
installer gets garbage or hangs. Use **`cmd.exe` with a file redirect**:

```bat
:: answers.txt — one answer per line, in the order the installer prompts
y
1
y
```

```bat
cd <installer>
install.cmd < answers.txt
```

(or `run.cmd` / the installer's main `.cmd`, depending on the package). The exact
answers are: confirm device/board **HMUF02**, select the staged Linux image
`dist\openstick-hmuf02-linux.zip`, confirm the flash (`y`) and confirm the final
wipe/reboot prompt.

During flashing the installer **reads back 27 regions** from the device to verify
the write. Wait until it completes and reports success — do not unplug early.
If EDL throws the `Sector size in XML 4096 ... 512` error after a reset, unplug the
stick physically, re-enter EDL with the pinhole, and re-run.

### 6.5 First boot

After a successful flash the stick reboots into Debian. On the PC, the stick's USB
gadget exposes a network adapter that gives the PC an address on `192.168.5.x` and
the stick is at `192.168.5.1`. If your PC does not get an address automatically,
set the USB adapter to static `192.168.5.2/255.255.255.0`, gateway `192.168.5.1`.

---

## 7. First login and the clock fix

Log in over SSH:

```powershell
ssh user@192.168.5.1
# password: [YOUR_USER_PASSWORD]
```

The stock OpenStick Debian account is **`user` / `1`** with passwordless `sudo`
(`sudo -i` works without a password).

**Immediately fix the clock (no RTC battery).** The stick has no coin-cell RTC, so
after every power-loss the clock is wrong until NTP syncs. `apt` and HTTPS fail
with certificate/validity errors until the time is right:

```bash
sudo systemctl restart systemd-timesyncd
timedatectl status        # confirm "System clock synchronized: yes"
date -u
```

Do this **before any `apt-get update` / `apt-get install`**. Repeat the restart
after every cold boot if the clock is off.

Verify basics:

```bash
uname -a                  # Linux openstick-debian 6.6.0-msm8916 ... aarch64
free -m                   # ~317 MiB usable RAM
lsblk
ip -4 addr show usb1      # 192.168.5.1 (USB RNDIS)
```

Now continue with [docs/02-memory-and-desktop.md](02-memory-and-desktop.md).

---

## 8. Why EDL partition-flashing an old `boot.img` + `rootfs.img` fails

An earlier attempt flashed an older `boot.img` and `rootfs.img` directly to their
partitions with EDL (partition writes only, not the 1-Click raw-image flow).
Result: the stick enumerated as an **Android ADB gadget** (`18D1:D001`, Google ADB
interface) instead of booting Linux.

What actually happened:

- The old `boot.img` (Android boot image with an old kernel) and the `rootfs.img`
  do not match each other or the board's expected layout/kernel. The boot chain
  loads the Android kernel/initramfs, which brings up the Android USB gadget
  (`18D1:D001` ADB) and never starts Debian's `/boot/extlinux` + `6.6.0-msm8916`
  kernel on `mmcblk0p13` / rootfs on `mmcblk0p14`.
- On this device `/boot` is a separate ext2 partition (`mmcblk0p13`) holding
  `vmlinuz`, dtbs and `extlinux`, and `/` is `mmcblk0p14` (ext4). A standalone old
  `boot.img`/`rootfs.img` pair does not reproduce that layout.

**Rule:** only flash with the **1-Click raw-image flash** (`dist/openstick-hmuf02-linux.zip`
for HMUF02). Do not mix and match old partition images (`boot.img`, `rootfs.img`)
unless you know the exact build they came from and the kernel/DTB match.

To recover from bad experiments, restore the full backup or re-run the 1-Click
installer; see [docs/05-backup-and-recovery.md](05-backup-and-recovery.md).
