# OpenStick Web Desktop

Turn a stock **OpenStick** (Qualcomm MSM8916 / HMUF02 "UFI / HiMI" 4G LTE USB dongle)
into a headless, browser-accessible Linux desktop running **OpenStick Debian 13 (trixie)**
with Openbox, VNC, noVNC, Wi-Fi/LTE managers, GPIO/LED tools, lightweight browsers,
retro games, Doom, GTA 1997 (DOS) and AI chat clients — all on **317 MiB of RAM**.

Everything here was done by hand on a real device and is documented step by step,
including the mistakes and how they were fixed.

> **Status:** working device, verified over USB (`192.168.5.1`) and Wi-Fi
> (`[STICK_LAN_IP]`), surviving reboots. See the screenshots below.

---

## Table of contents

| Doc | What it covers |
|-----|----------------|
| [docs/01-flashing-debian.md](docs/01-flashing-debian.md) | EDL flashing: reset pinhole, Zadig WinUSB, `bkerler/edl`, stock backup, OpenStick 1-Click installer, first login |
| [docs/02-memory-and-desktop.md](docs/02-memory-and-desktop.md) | zram + swapfile, Xorg/Openbox/VNC/noVNC install, VNC password, Openbox menu, PCManFM/tint2 desktop |
| [docs/03-network-apps.md](docs/03-network-apps.md) | Wi-Fi client + Wi-Fi Manager, LTE/SIM Manager, NetSurf/Dillo, Doom, GTA, Crush AI, aichat, LEDs, ROMs and emulators |
| [docs/04-gpio-and-cpu.md](docs/04-gpio-and-cpu.md) | GPIO facts and GPIO Manager, CPU frequency/OPP limits, `cpu-mode`, temps, planned future work |
| [docs/05-backup-and-recovery.md](docs/05-backup-and-recovery.md) | Full kernel-level backup, artifacts, sha256, exact restore commands, EDL offline dump |
| [docs/06-lessons-and-gotchas.md](docs/06-lessons-and-gotchas.md) | Hard-won lessons: HID gadget, EDL sector errors, PowerShell `y`, BOM/CRLF, XAUTHORITY, apt proxy, icons, NTP |
| [scripts/README.md](scripts/README.md) | What each helper script in `scripts/` does and how to run it |
| [backup-artifacts/README.md](backup-artifacts/README.md) | What belongs in `backup-artifacts/` (extracted `artifacts.tar.gz`) |

---

## Device specifications

| Item | Value |
|------|-------|
| Device | OpenStick — Qualcomm MSM8916 / HMUF02 "UFI / HiMI" 4G LTE USB dongle (UZ801-class PCB, HMUF02-V05) |
| SoC | Qualcomm MSM8916, 4x ARM Cortex-A53 (aarch64) |
| RAM | 512 MB installed, **~317 MiB usable** by Linux |
| Storage | 4 GB eMMC (`/dev/mmcblk0`, 3.6 GiB usable; `mmcblk0boot0/1` 4 MiB each) |
| Display | none (headless) — 1280x720 virtual X11 desktop served over VNC + noVNC |
| Modem | MSM8916 internal LTE modem (ModemManager `mmcli -m 0`), no SIM inserted at time of writing |
| Wi-Fi | internal Wi-Fi via MSM8916 (wlan0/phy0), USB gadget RNDIS `usb1` on 192.168.5.1 |
| LEDs | `red:power` (GPIO 72), `green:wlan` (GPIO 71), `blue:wan` (GPIO 73) |
| OS | OpenStick Debian 13 (trixie), kernel `6.6.0-msm8916 #6 SMP PREEMPT`, aarch64 |
| Boot | `/boot` on mmcblk0p13 (ext2, 64M), rootfs on mmcblk0p14 (ext4, 3.5G) |
| Login | `user` / `1`, passwordless sudo |
| Temps | ~46–52 °C under light load |

Stock firmware before flashing: HiMI Android (the dongle exposes an Android USB gadget /
ADB when booted with its stock boot image).

---

## Features (all installed and verified where possible)

- **Web desktop** — TigerVNC on `127.0.0.1:5901` (1280x720x16) + noVNC via
  `websockify` on `0.0.0.0:6080`. Open in any browser: `http://<device-ip>:6080/vnc.html`.
- **Memory** — `zram-tools` lz4 (50% = 158.7M) + 512M swapfile, `vm.swappiness=60`,
  ~670 MiB total swap on a 317 MiB RAM device.
- **Window manager** — Openbox with the custom `OpenStick-Modern` dark theme, tint2 panel
  (with launchers + clock), PCManFM desktop with wallpaper, Breeze icons, Adwaita-dark GTK.
- **Right-click root menu** — Internet submenu (NetSurf, Dillo, Wi-Fi Manager), LXTerminal,
  Files, Text Editor, AI Chat (aichat), System Monitor (htop), Play Doom, Play GTA (demo),
  LEDs submenu (Auto, Traffic blink, Power light only, All off, Test flash), Reboot,
  Power Off, LTE / SIM Settings, Settings submenu.
- **Settings submenu** — obconf, lxappearance, lxrandr, nm-connection-editor, Openbox
  Autostart, Restart Openbox, Reload Desktop, LTE / SIM Settings, GPIO Manager (advanced),
  CPU: Performance / Balanced (`cpu-mode`).
- **Wi-Fi** — NetworkManager; `home-wifi` saved (autoconnect), `hotspot` saved with
  autoconnect=no, smarter `wifi-watchdog` that reconnects `home-wifi` only when AP
  `[YOUR_HOME_SSID]` is visible and wlan0 is disconnected.
- **Wi-Fi Manager app** — scan/join any SSID with password, saved profiles
  (activate/forget), disconnect, advanced editor (`nm-connection-editor`).
- **LTE / SIM Manager app** — `mmcli` + `nmcli` + `yad`: model, IMEI, state, fail reason,
  SIM status, APN set, connect/disconnect, autoconnect toggle, SIM PIN unlock.
  *No SIM was inserted, so end-to-end LTE data is untested.* `gsm.auto-config=no`,
  so the APN must be set manually.
- **Browsers** — NetSurf (GTK) and Dillo, both verified rendering a local test page.
- **Doom** — Chocolate Doom 3.1.0 with Freedoom IWAD, `/usr/local/bin/play-doom`.
- **GTA 1997 DOS demo** — DOSBox + `DEMO8.EXE`, `/usr/local/bin/play-gta`.
- **AI chat** — Crush (ARM64 `.deb`) and `aichat` 0.30.0 (musl static binary).
- **LEDs** — `red:power=default-on`, `green:wlan=phy0assoc`, `blue:wan=heartbeat`,
  persisted by `usb-leds.service`; `led-mode auto|traffic|power|off|test`;
  `led-test` sequential flasher.
- **GPIO** — GPIO Manager (libgpiod v2 + yad) showing `gpiochip0` (1000000.pinctrl,
  122 lines; 8 kernel-owned) and `gpiochip1/2` (PMIC, 4 lines each).
- **Games** — Stella 7.0 with 12 homebrew Atari 2600 ROMs and gnuboy-sdl
  (`/usr/games/sdlgnuboy`) with 3 open-source Game Boy ROMs.
- **CPU** — `cpu-perf.service` pins performance governor (max stock OPP 998.4 MHz);
  `cpu-mode [performance|balanced|status]` toggle.
- **Backup** — full live block-level image + artifacts + checksums (see
  [docs/05-backup-and-recovery.md](docs/05-backup-and-recovery.md)).

---

## Final access URLs

| Access path | URL / address | Notes |
|-------------|---------------|-------|
| **Desktop over USB** | http://192.168.5.1:6080/vnc.html | USB RNDIS gadget (`usb1`), host side 192.168.5.x |
| **Desktop over Wi-Fi** | http://[STICK_LAN_IP]:6080/vnc.html | IP assigned by the home router DHCP (verify after joining a different network) |
| **VNC password** | `[YOUR_VNC_PASSWORD]` | Passed through `printf '[YOUR_VNC_PASSWORD]' \| vncpasswd -f` (VNC limits to 8 chars) |
| **SSH over USB** | `ssh user@192.168.5.1` | password `[YOUR_USER_PASSWORD]`, passwordless `sudo` |
| **SSH over Wi-Fi** | `ssh user@[STICK_LAN_IP]` | same credentials |
| **VNC server (internal)** | `127.0.0.1:5901` | localhost only, 1280x720x16, `:1` display |

SSH login:

```
ssh user@192.168.5.1
# password: [YOUR_USER_PASSWORD]
```

If the host does not get a 192.168.5.x address automatically, configure the USB
network adapter on your PC with a static IP `192.168.5.2/24` and gateway `192.168.5.1`.

---

## Quick start (new user)

Checklist — follow the linked doc for each step:

1. [ ] **Read the safety warnings below.** Do not expose the desktop to the internet.
2. [ ] **Back up the stock device first** (optional but recommended). Follow
       [docs/01-flashing-debian.md](docs/01-flashing-debian.md) → "Back up stock first"
       (EDL backup of `full_emmc.bin` + calibration partitions).
3. [ ] **Flash OpenStick Debian 13** using the OpenStick 1-Click installer v0.0.7
       (`openstick-hmuf02-linux.zip`) — [docs/01-flashing-debian.md](docs/01-flashing-debian.md).
4. [ ] **Connect by USB**: `ssh user@192.168.5.1` (password `[YOUR_USER_PASSWORD]`).
5. [ ] **Fix the clock before `apt`**: `sudo systemctl restart systemd-timesyncd`
       (there is no RTC battery; apt/HTTPS fails with a wrong clock).
6. [ ] **Install the desktop stack and memory tuning** —
       [docs/02-memory-and-desktop.md](docs/02-memory-and-desktop.md):
       zram + swapfile, `xorg openbox lxterminal pcmanfm mousepad htop dbus-x11
       tigervnc-standalone-server novnc websockify`, VNC password `[YOUR_VNC_PASSWORD]`,
       `vncserver-openstick.service` + `novnc.service`.
7. [ ] **Open the web desktop**: http://192.168.5.1:6080/vnc.html (password `[YOUR_VNC_PASSWORD]`).
8. [ ] **Join your Wi-Fi** (or edit `home-wifi`) — [docs/03-network-apps.md](docs/03-network-apps.md).
       Use the **Wi-Fi Manager** desktop icon (scan → Join Network → enter password).
9. [ ] **Run the app setup scripts** from `scripts/` (or copy their files to the device):
       - `add_settings_wifi_games.sh` — Settings menu, Wi-Fi launcher, Stella + gnuboy launchers.
       - `wifi_manager.py`, `lte-manager.py`, `gpio_manager.py` — GUI managers (see
         [scripts/README.md](scripts/README.md) for install locations).
       - `modernize.sh` — dark theme, Breeze icons, tint2 panel, wallpaper, desktop grid.
       - `cpu_mode.sh` — copy to `/usr/local/bin/cpu-mode` and enable `cpu-perf.service`.
10. [ ] **Get ROMs** (12 Atari 2600 homebrew + 3 Game Boy homebrew) into
        `/home/user/ROMs/atari2600/` and `/home/user/ROMs/gameboy/`
        — [docs/03-network-apps.md](docs/03-network-apps.md).
11. [ ] **Make your own full backup** —
        [docs/05-backup-and-recovery.md](docs/05-backup-and-recovery.md).
12. [ ] **Reboot once** and re-check the desktop over noVNC (services: `vncserver-openstick`,
        `novnc`, `wifi-watchdog`, `usb-gadget`, `usb-leds`, `cpu-perf`).

---

## RAM and disk metrics

Measured on the device (see [docs/05-backup-and-recovery.md](docs/05-backup-and-recovery.md) artifacts):

| Metric | Value |
|--------|-------|
| Usable RAM | ~317 MiB |
| zram0 swap (lz4, 50% of RAM) | 158.7 MiB (`/dev/zram0`) |
| Swapfile | 512 MiB |
| Total swap | ~670 MiB |
| `vm.swappiness` | 60 |
| CPU max OPP (stock) | 998.4 MHz (998400 kHz); writing 1200000 is clamped/rejected |
| Idle/light-load temps | ~46–52 °C |
| eMMC total | 3.6 GiB (`mmcblk0`) |
| `/` (mmcblk0p14 rootfs, ext4) | 3.5 GiB |
| `/boot` (mmcblk0p13, ext2) | 64 MiB |
| modem firmware partition (p3, vfat) | 64 MiB |
| persist (p6, ext4) | 32 MiB |
| boot0 / boot1 | 4 MiB each |

Memory-saving choices that keep the desktop usable on 317 MiB:

- `nm-applet` removed from Openbox autostart (saves ~47 MB RSS) in favour of the
  on-demand `wifi-manager` yad app.
- PCManFM desktop trimmed: `show_trash=0`, `show_mounts=0`.
- Lightweight apps only (NetSurf/Dillo, LXTerminal, Mousepad, htop, yad).

---

## Safety warnings

> **LAN ONLY. Never expose port 6080 (or 5901) to the internet.**

- The noVNC page has **no TLS and no login other than the VNC password**
  (`[YOUR_VNC_PASSWORD]`). VNC passwords are limited to 8 characters and are not a strong
  security boundary. Use it only on your own trusted LAN, or through an SSH tunnel
  if you need remote access:
  `ssh -L 6080:127.0.0.1:6080 user@192.168.5.1`.
- Do **not** forward port 6080 on your router, do **not** put the device in a DMZ.
- The `user` account has passwordless sudo and the password is `1` — change it
  (`passwd`) before using the stick on a shared network.
- **GPIO:** there is no external GPIO header. The 122 pinctrl lines include pins
  muxed to Wi-Fi/eMMC/UART/USB/LEDs; driving lines owned by the kernel can break
  Wi-Fi, storage, USB or boot. `gpio-manager` refuses to touch kernel-owned lines.
  See [docs/04-gpio-and-cpu.md](docs/04-gpio-and-cpu.md).
- **Overclocking is not supported by the stock kernel/DT.** Writing a higher
  frequency is clamped. Any real overclock is future work and carries risk of
  instability/overheating (the stick has no active cooling).
- **Flashing** can brick the device. Always back up the stock eMMC and calibration
  partitions first, and use the 1-Click raw-image flash only.

---

## Repository layout

```
openstick-web-desktop/
├── README.md
├── docs/
│   ├── 01-flashing-debian.md
│   ├── 02-memory-and-desktop.md
│   ├── 03-network-apps.md
│   ├── 04-gpio-and-cpu.md
│   ├── 05-backup-and-recovery.md
│   ├── 06-lessons-and-gotchas.md
│   └── images/              # evidence screenshots (16)
├── scripts/                 # helper scripts used on the device
│   └── README.md
└── backup-artifacts/        # (user) extracted backup artifacts.tar.gz
    └── README.md
```

---

## Screenshot gallery

All screenshots are captured from the real device (1280x720 VNC display via `scrot`).

### Desktop evolution

| Initial Openbox desktop (verification) | Right-click root menu + Settings |
|---|---|
| ![verify_desktop](docs/images/verify_desktop.png) | ![verify_menu2](docs/images/verify_menu2.png) |
| First desktop after `add_settings_wifi_games.sh`; Settings submenu added via pipe-menu. | Root Openbox menu: LXTerminal, Files, Text Editor, AI Chat, htop, Doom, GTA, LEDs, Reboot/Power Off, LTE/SIM Settings, Settings submenu. |

| Modern dark theme | Breeze icons + dark GTK |
|---|---|
| ![modern_desktop](docs/images/modern_desktop.png) | ![modern_desktop2](docs/images/modern_desktop2.png) |
| `OpenStick-Modern` Openbox theme, tint2 panel launchers and generated wallpaper. | After applying the Breeze icon theme and Adwaita-dark GTK settings. |

| Browsers added | Full final desktop |
|---|---|
| ![modern_desktop3](docs/images/modern_desktop3.png) | ![final_desktop](docs/images/final_desktop.png) |
| NetSurf and Dillo launchers added to desktop, panel and root menu. | Complete app grid before trimming. |

| Lean desktop (nm-applet removed, trash/mounts hidden) | After reboot |
|---|---|
| ![final_lean](docs/images/final_lean.png) | ![final_after_reboot](docs/images/final_after_reboot.png) |
| Lean configuration freeing RAM on the 317 MiB stick. | Everything persisted across a full reboot: desktop grid, tint2 panel, noVNC still up. |

### Network managers

| Wi-Fi Manager scanning | LTE / SIM Manager |
|---|---|
| ![verify_wifi_mgr](docs/images/verify_wifi_mgr.png) | ![verify_lte3](docs/images/verify_lte3.png) |
| Wi-Fi Manager (yad + nmcli): scan list with signal strength, Join Network / Saved Profiles / Disconnect / Advanced Editor. | LTE / SIM Manager (mmcli + nmcli + yad). No SIM inserted: IMEI shown, state `failed`, fail reason `sim-missing`. |

| Join Wi-Fi Network dialog | GPIO Manager |
|---|---|
| ![verify_join_dialog](docs/images/verify_join_dialog.png) | ![verify_gpio2](docs/images/verify_gpio2.png) |
| Join dialog with network combo box and password prompt. | GPIO Manager: gpiochip0 (1000000.pinctrl, 122 lines, 8 kernel-owned) and PMIC gpiochip1/2 (4 free lines each). |

### Browsers and emulators

| NetSurf | Dillo |
|---|---|
| ![verify_netsurf](docs/images/verify_netsurf.png) | ![verify_dillo](docs/images/verify_dillo.png) |
| NetSurf GTK rendering the local browser test page from `127.0.0.1:8765`. | Dillo rendering the same local test page. |

| Stella 7.0 (Atari 2600) | gnuboy-sdl (Game Boy) |
|---|---|
| ![verify_stella2](docs/images/verify_stella2.png) | ![verify_gnuboy](docs/images/verify_gnuboy.png) |
| Stella running the homebrew ROM `halo2600.bin`. | gnuboy-sdl (`/usr/games/sdlgnuboy`) running FlappyBoy. |

> Note: two additional captures (`desktop_screenshot.png`, `desktop_screenshot2.png`)
> were requested but did not exist in the capture folder, so they are not included.
