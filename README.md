<h1 align="center">OpenStick Headless Web Desktop</h1>

<p align="center">
  <b>A full browser-accessible Linux desktop squeezed into a USB 4G LTE dongle — 317 MiB of RAM, no Chromium, no XFCE, no GNOME.</b>
</p>

<p align="center">
  <img alt="Debian 13" src="https://img.shields.io/badge/Debian-13-A81D33?style=flat-square">
  <img alt="SoC MSM8916" src="https://img.shields.io/badge/SoC-MSM8916-02569B?style=flat-square">
  <img alt="RAM 317 MiB" src="https://img.shields.io/badge/RAM-317%20MiB-orange?style=flat-square">
  <img alt="Desktop noVNC" src="https://img.shields.io/badge/Desktop-noVNC-2E8B57?style=flat-square">
  <img alt="Openbox" src="https://img.shields.io/badge/Window%20Manager-Openbox-1E90FF?style=flat-square">
  <img alt="Verified on real hardware" src="https://img.shields.io/badge/Verified-on%20real%20hardware-007EC6?style=flat-square">
  <a href="LICENSE"><img alt="License MIT" src="https://img.shields.io/badge/License-MIT-brightgreen?style=flat-square"></a>
  <a href="CONTRIBUTING.md"><img alt="PRs Welcome" src="https://img.shields.io/badge/PRs-Welcome-ff69b4?style=flat-square"></a>
</p>

> **Status:** working on real hardware — verified over USB RNDIS and Wi-Fi, surviving full reboots.
> Built by hand from stock HiMI Android to OpenStick Debian 13, with every step, mistake and fix documented.

Turn a stock **OpenStick** (Qualcomm MSM8916 / HMUF02 "UFI / HiMI" 4G LTE USB dongle) into a
headless, browser-accessible Linux desktop running **Debian 13 (trixie)** with Openbox, VNC,
noVNC, Wi-Fi/LTE/Bluetooth/GPS managers, GPIO/LED tools, lightweight browsers, retro games, Doom, the
GTA 1997 DOS demo and AI chat clients — all on **317 MiB of usable RAM**.

---

## Table of contents

- [Why this project?](#why-this-project)
- [At a glance](#at-a-glance)
- [Features](#features)
- [Screenshots](#screenshots)
- [Quick Start (TL;DR)](#quick-start-tldr)
- [Full Step-by-Step Guides](#full-step-by-step-guides)
- [Hardware & Performance Notes](#hardware--performance-notes)
- [Roadmap / Next Experiments](#roadmap--next-experiments)
- [Backup & Recovery](#backup--recovery)
- [Repository layout](#repository-layout)
- [Contributing](#contributing)
- [License](#license)

---

## Why this project?

The device is a cheap USB 4G LTE dongle: a **Qualcomm MSM8916** SoC with **512 MB of RAM
(~317 MiB usable)** and a **4 GB eMMC (3.6 GiB usable)**. It ships with a locked-down HiMI
Android USB gadget, not a desktop.

The obvious stack — Chromium or Firefox on XFCE or GNOME — simply cannot run here. This project
answers a simple challenge:

> **Can a $20 USB 4G dongle become a genuinely usable, browser-accessible Linux desktop
> without Chromium/Firefox, XFCE or GNOME?**

The answer is **yes**, by assembling a deliberately tiny stack by hand:

- **Memory:** zram with lz4 compression plus a 512 MiB swapfile on eMMC (~670 MiB total swap),
  with a lean desktop and no `nm-applet` in the background.
- **Desktop:** Openbox + tint2 + PCManFM with a custom dark theme, served remotely by
  **TigerVNC + noVNC** on a 1280x720x16 virtual display.
- **Applications:** NetSurf and Dillo for the web, LXTerminal/Mousepad/htop for daily work,
  and yad + `nmcli`/`mmcli` GUIs for Wi-Fi and LTE.
- **Extras:** LEDs, GPIO inspection, Atari 2600 and Game Boy emulators, Chocolate Doom,
  GTA 1997 DOS demo, and AI chat clients.

Everything was tested on a real stick, and every guide records the failures along the way
(EDL sector-size errors, BOM/CRLF breakage, `sudo` dropping `XAUTHORITY`, and more).

---

## At a glance

| | |
|---|---|
| **Device** | OpenStick 4G LTE USB dongle — UZ801-class PCB, HMUF02-V05 ("UFI / HiMI") |
| **SoC** | Qualcomm MSM8916, 4x ARM Cortex-A53 (aarch64) |
| **RAM** | 512 MB installed, **~317 MiB usable** by Linux |
| **Storage** | 4 GB eMMC (`/dev/mmcblk0`, **3.6 GiB usable**); rootfs ext4 3.5 GiB (`mmcblk0p14`), `/boot` ext2 64 MiB (`mmcblk0p13`) |
| **OS / kernel** | OpenStick Debian 13 (trixie), kernel `6.6.0-msm8916 #6 SMP PREEMPT`, aarch64 |
| **Display / remote access** | No physical display — 1280x720x16 virtual X11 desktop via TigerVNC (`127.0.0.1:5901`) + noVNC/websockify (`:6080`) |
| **Desktop / panel** | Openbox (`OpenStick-Modern` dark theme), tint2 panel, PCManFM desktop, Breeze icons, Adwaita-dark GTK |
| **Browsers** | NetSurf (GTK) and Dillo |
| **Emulators / games** | Stella 7.0 (Atari 2600), gnuboy-sdl (Game Boy), Chocolate Doom 3.1.0 + Freedoom, GTA 1997 DOS demo (DOSBox) |
| **AI chat** | Crush (ARM64 `.deb`) and aichat 0.30.0 |
| **Network** | Internal Wi-Fi (`wlan0`) via NetworkManager, USB RNDIS gadget on `192.168.5.1`, internal MSM8916 LTE modem via ModemManager |
| **LEDs** | `red:power` (GPIO 72), `green:wlan` (GPIO 71), `blue:wan` (GPIO 73) |
| **Idle footprint** | ~317 MiB usable RAM + ~670 MiB swap (158.7 MiB zram lz4 + 512 MiB swapfile, `vm.swappiness=60`); idle/light-load temps ~46–52 °C; stock CPU max OPP 998.4 MHz |
| **Intentionally absent** | Chromium, Firefox, XFCE, GNOME, a heavy display manager |

---

## Features

### 🖥️ Web Desktop
- **TigerVNC + noVNC** — TigerVNC server on `127.0.0.1:5901` (1280x720x16) exposed by
  `websockify` on `:6080`; open `http://192.168.5.1:6080/vnc.html` from any browser.
- **Openbox desktop** — `OpenStick-Modern` dark theme, tint2 panel with launchers and clock,
  PCManFM desktop with wallpaper and tidy icon grid, Breeze icons, Adwaita-dark GTK.
- **Right-click root menu** — Internet (NetSurf, Dillo, Wi-Fi Manager), LXTerminal, Files,
  Text Editor, AI Chat (aichat), System Monitor (htop), Play Doom, Play GTA (demo), LEDs
  submenu, Reboot/Power Off, LTE / SIM Settings, Settings submenu.
- **Settings submenu** — obconf, lxappearance, lxrandr, nm-connection-editor, Openbox
  Autostart, Restart Openbox, Reload Desktop, LTE / SIM Settings, GPIO Manager, CPU mode.
- **AI chat clients** — Crush and aichat installed for local/remote model chat.

### 📶 Network Management
- **Wi-Fi Manager** — yad + `nmcli` GUI: scan nearby networks, join any SSID with a password,
  manage saved profiles (activate/forget), disconnect, open the advanced editor.
- **`home-wifi` profile + watchdog** — saved profile `[YOUR_HOME_SSID]` with autoconnect;
  `wifi-watchdog` reconnects only when the home AP is visible and `wlan0` is disconnected.
- **LTE / SIM Manager** — yad + `mmcli`/`nmcli` GUI: model, IMEI, modem state, fail reason, SIM
  status, signal values, APN editor + **Auto APN** (operator scan +
  mobile-broadband-provider-info database with a Bangladesh MCC 470 fallback),
  connect/disconnect, autoconnect toggle, allowed modes, SIM PIN unlock, generic USSD.
  *No SIM was inserted during testing, so end-to-end LTE data is untested; `gsm.auto-config=no`
  means the APN must be set manually.*
- **Bluetooth Manager** — yad + `bluetoothctl`/BlueALSA GUI: controller info, paired devices,
  discoverable/pairable timeouts, scan + Just Works pairing, connect/disconnect/remove,
  per-device alias/trust/block settings, A2DP test tone. Headless pairing runs through
  `bt-agent.py`; discoverability is off by default (180 s timeout when enabled from the GUI).
- **GPS Manager** — yad + `mmcli` GUI for the Quectel EC25 GNSS receiver: modem/SIM status, GPS
  state and enabled sources, fix details (latitude, longitude, altitude, speed, heading, time,
  satellites) with OpenStreetMap and Google Maps links, Start GPS / Stop GPS. Works without a
  SIM; assisted GPS (AGPS) needs mobile data.

### 🧰 Utilities & Testing
- **File Drop** — `filedrop.py` + `openstick-filedrop.service` (port 8088): token-protected
  stdlib web app for moving music, video and text between the stick, computer and phone.
- **Portrait mode** — `portrait-mode` (`scripts/portrait_mode.sh`) toggles the desktop between
  1280x720 landscape and 720x1280 portrait on the TigerVNC display with `xrandr` (with a
  mode-set fallback when rotation is rejected).
- **Hardware simulator** — `simulator/` runs the yad managers under WSL2 against mock
  `nmcli`/`mmcli`/`bluetoothctl`/`gpiod` CLIs with a flock-protected JSON state file and
  `run-sim.sh`; see `simulator/README.md`.

### 🎮 Retro Console Gaming
- **Atari 2600** — Stella 7.0 with 12 open-source homebrew ROMs.
- **Game Boy** — gnuboy-sdl (`/usr/games/sdlgnuboy`) with 3 open-source homebrew ROMs.
- **Doom** — Chocolate Doom 3.1.0 with Freedoom IWAD (`/usr/local/bin/play-doom`).
- **GTA 1997 DOS demo** — DOSBox + `DEMO8.EXE` (`/usr/local/bin/play-gta`).

### 🔌 GPIO & Hardware
- **GPIO Manager** — libgpiod v2 + yad GUI listing `gpiochip0` (`1000000.pinctrl`, 122 lines,
  8 kernel-owned) and PMIC `gpiochip1`/`gpiochip2` (4 lines each), with a hard refusal to
  touch kernel-owned lines.
- **LED control** — `usb-leds.service` persists `red:power=default-on`,
  `green:wlan=phy0assoc`, `blue:wan=heartbeat`; `led-mode auto|traffic|power|off|test` and
  `led-test` provide manual control and a sequential flasher.

### ⚡ CPU Performance
- **Memory stack** — zram lz4 (50% of RAM = 158.7 MiB) + 512 MiB swapfile, `vm.swappiness=60`.
- **`cpu-perf.service`** pins the `performance` governor at the stock maximum OPP
  **998.4 MHz**; `cpu-mode performance|balanced|status` toggles between performance and
  `schedutil` for cooler idle operation.
- **Lean by design** — no heavy desktop, no `nm-applet` (~47 MB RSS saved), trimmed PCManFM
  desktop, lightweight apps only.

### 🎨 Modern Look
- **Generated wallpaper** — dark aurora/grid/ribbon 1280x720 wallpaper (`scripts/gen_wallpaper.py`).
- **Cohesive theme** — custom Openbox theme, Breeze icons, Adwaita-dark GTK, tint2 panel
  with launchers and clock, plus pre-arranged desktop icons.

---

## Screenshots

All screenshots were captured from the real device's 1280x720 VNC display with `scrot`.

| | |
|:---:|:---:|
| [![Full desktop after reboot](docs/images/final_after_reboot.png)](docs/images/final_after_reboot.png) | [![Modern desktop](docs/images/modern_desktop3.png)](docs/images/modern_desktop3.png) |
| **After full reboot** — desktop grid, tint2 panel and noVNC all persisted. | **Modern desktop** — OpenStick-Modern theme, Breeze icons, wallpaper and app launchers. |
| [![Openbox root menu](docs/images/verify_menu2.png)](docs/images/verify_menu2.png) | [![Wi-Fi Manager](docs/images/verify_wifi_mgr.png)](docs/images/verify_wifi_mgr.png) |
| **Openbox root menu** — apps, browsers, games, LEDs, LTE/SIM and Settings. | **Wi-Fi Manager** — scan list with signal strength, Join Network, Saved Profiles. |
| [![LTE / SIM Manager](docs/images/verify_lte3.png)](docs/images/verify_lte3.png) | [![GPIO Manager](docs/images/verify_gpio2.png)](docs/images/verify_gpio2.png) |
| **LTE / SIM Manager** — modem state, fail reason (`sim-missing`), APN controls; no SIM inserted. | **GPIO Manager** — gpiochip0 (122 lines, 8 kernel-owned) and PMIC chips. |
| [![NetSurf rendering a local page](docs/images/verify_netsurf.png)](docs/images/verify_netsurf.png) | [![Dillo rendering a local page](docs/images/verify_dillo.png)](docs/images/verify_dillo.png) |
| **NetSurf** — GTK browser rendering the local test page. | **Dillo** — ultra-light browser rendering the same local test page. |
| [![Stella Atari 2600](docs/images/verify_stella2.png)](docs/images/verify_stella2.png) | [![gnuboy Game Boy](docs/images/verify_gnuboy.png)](docs/images/verify_gnuboy.png) |
| **Stella 7.0** — homebrew Atari 2600 ROM running. | **gnuboy-sdl** — Game Boy homebrew ROM running. |

---

## Quick Start (TL;DR)

Full commands and explanations live in the linked guides.

1. **Back up the stock stick, then flash OpenStick Debian 13** — enter EDL mode, install the
   WinUSB driver with Zadig, take an EDL backup of the stock eMMC and calibration partitions,
   then flash with the OpenStick 1-Click installer v0.0.7.
   See [docs/01-flashing-debian.md](docs/01-flashing-debian.md).
2. **Connect over USB and fix the clock first** — `ssh user@192.168.5.1` with password
   `[YOUR_USER_PASSWORD]` (host side `[HOST_USB_IP]/24`, gateway `192.168.5.1` if DHCP does not
   assign one). There is no RTC battery: restart `systemd-timesyncd` before any `apt`/HTTPS.
   See [docs/02-memory-and-desktop.md](docs/02-memory-and-desktop.md).
3. **Tune memory and install the lean desktop** — zram lz4 + 512 MiB swapfile, Xorg/Openbox/
   tint2/PCManFM, TigerVNC on `127.0.0.1:5901`, noVNC on `:6080`; set VNC password
   `[YOUR_VNC_PASSWORD]`. Open `http://192.168.5.1:6080/vnc.html`.
   See [docs/02-memory-and-desktop.md](docs/02-memory-and-desktop.md).
4. **Get online** — join your Wi-Fi with the Wi-Fi Manager desktop app (profile
   `[YOUR_HOME_SSID]`). Optionally inspect/configure the LTE connection with LTE / SIM Manager
   and set your APN manually (LTE data is untested without a SIM).
   See [docs/03-network-apps.md](docs/03-network-apps.md). Bluetooth and GPS are covered in
   [docs/08-bluetooth-manager.md](docs/08-bluetooth-manager.md) and
   [docs/09-gps-manager.md](docs/09-gps-manager.md).
5. **Deploy helper scripts, then make your own backup** — run `add_settings_wifi_games.sh` and
   `modernize.sh` from the stick, install the managers and `cpu-mode`
   (see [scripts/README.md](scripts/README.md)), add ROMs, then take a kernel-level backup and
   verify checksums. See [docs/05-backup-and-recovery.md](docs/05-backup-and-recovery.md).

> **LAN only:** never expose port 6080 (or 5901) to the internet. The noVNC page has no TLS and
> only an 8-character VNC password. Use it on a trusted LAN or through an SSH tunnel:
> `ssh -L 6080:127.0.0.1:6080 user@192.168.5.1`.

---

## Full Step-by-Step Guides

| Guide | What it covers |
|---|---|
| [docs/01-flashing-debian.md](docs/01-flashing-debian.md) | EDL mode, Zadig WinUSB, `bkerler/edl`, stock backup, OpenStick 1-Click installer, first login and clock fix |
| [docs/02-memory-and-desktop.md](docs/02-memory-and-desktop.md) | zram + swapfile, Xorg/Openbox/VNC/noVNC install, VNC password, Openbox menu, PCManFM/tint2 desktop |
| [docs/03-network-apps.md](docs/03-network-apps.md) | Wi-Fi client + watchdog, Wi-Fi Manager, LTE/SIM Manager, NetSurf/Dillo, Doom, GTA, Crush/aichat, LEDs, ROMs and emulators |
| [docs/04-gpio-and-cpu.md](docs/04-gpio-and-cpu.md) | GPIO chips and safe line ownership, GPIO Manager, CPU OPP limits, `cpu-mode`, temperatures, future work |
| [docs/05-backup-and-recovery.md](docs/05-backup-and-recovery.md) | Full kernel-level backup, artifact collection, sha256, restore commands and EDL offline dump |
| [docs/06-lessons-and-gotchas.md](docs/06-lessons-and-gotchas.md) | Hard-won lessons: HID gadget, EDL sector errors, PowerShell `y`, BOM/CRLF, XAUTHORITY, apt proxy, icons, NTP |
| [docs/07-bluetooth-lotus-stories-router.md](docs/07-bluetooth-lotus-stories-router.md) | Bluetooth module + BlueZ/BlueALSA bring-up, Wi-Fi watchdog race fix, offline TinyStories AI, Lotus DOSBox demo, router web admin |
| [docs/08-bluetooth-manager.md](docs/08-bluetooth-manager.md) | Bluetooth Manager GUI, headless Just Works pairing agent and boot persistence, audio notes |
| [docs/09-gps-manager.md](docs/09-gps-manager.md) | GPS Manager GUI for the Quectel EC25 GNSS receiver: status, map links, Start/Stop GPS, no-SIM behaviour |

Additional references: [scripts/README.md](scripts/README.md) (what each helper script does and
where it is installed) and [backup-artifacts/README.md](backup-artifacts/README.md) (what
belongs in the local artifacts folder).

---

## Hardware & Performance Notes

- **No heavy desktop or browser.** On 317 MiB usable RAM, Chromium/Firefox and XFCE/GNOME are
  not practical. The stack uses Openbox/tint2/PCManFM, NetSurf/Dillo, yad and terminal tools.
- **Memory strategy.** zram lz4 provides 158.7 MiB of compressed swap in RAM; a 512 MiB
  swapfile on eMMC brings total swap to ~670 MiB. `vm.swappiness=60` keeps the kernel willing
  to move cold pages into fast zram.
- **Desktop trimming.** `nm-applet` was removed from Openbox autostart (saving ~47 MB RSS) in
  favour of the on-demand Wi-Fi Manager; PCManFM hides trash and mount icons.
- **CPU and thermals.** Stock maximum OPP is **998.4 MHz**; writing a higher frequency is
  clamped by the kernel/device tree. `cpu-perf.service` pins `performance` for responsiveness,
  while `cpu-mode balanced` uses `schedutil` (200–998.4 MHz) for cooler idle operation.
  Idle/light-load temperatures are ~46–52 °C with no heatsink inside the plastic dongle.
- **GPIO caveats.** There is no external GPIO header. Most of the 122 pinctrl lines are muxed
  to Wi-Fi, eMMC, UART, USB, SIM and LEDs; touching kernel-owned lines can break Wi-Fi,
  storage, USB or boot. GPIO Manager refuses to request kernel-owned lines.
- **LTE / SIM untested end-to-end.** The modem is detected and the UI works, but no SIM was
  inserted at the time of writing. The modem reports `sim-missing`; `gsm.auto-config=no` means
  the APN must be set manually before a real SIM can connect.
- **No RTC battery.** The clock is wrong after every power loss; sync time with
  `systemd-timesyncd`/NTP before `apt` or HTTPS.
- **USB HID gadget.** Works only at runtime in these notes; enabling HID at boot breaks the
  boot path. Do not enable it at boot without isolating the change (see
  [docs/06-lessons-and-gotchas.md](docs/06-lessons-and-gotchas.md)).
- **Security.** LAN only — never port-forward 6080/5901 or place the device in a DMZ. The
  `user` account has passwordless sudo; change the default passwords (`passwd`,
  `vncpasswd`) before using the stick on any shared network.

---

## Roadmap / Next Experiments

These are planned ideas, **not applied to the current device**:

- **Improved cooling** — passive heatsink or thermal pads on the SoC/RAM shield, optionally a
  small 5 V fan; log `thermal_zone*/temp` under load to validate before/after.
- **Power management** — measure idle temperature and USB power draw for 24/7 operation; test
  whether unused CPU cores or regulators can be hot-unplugged for idle savings.
- **Safe CPU/device-tree overclock experiments** — the stock DT exposes no OPP above 998.4 MHz,
  so a real overclock requires patching the MSM8916 OPP table and rebuilding the DTB/kernel.
  This is risky: cool the stick first, and take a fresh kernel-level backup before each attempt
  ([docs/05-backup-and-recovery.md](docs/05-backup-and-recovery.md)).
- **Optional full GTA 1997 DOS data** — the current setup runs the demo (`DEMO8.EXE`); document
  and test adding the optional full game data in DOSBox.
- **Runtime USB HID retest** — revisit the runtime-only HID gadget after the earlier
  boot-time failure, isolating the change so the stick always boots.
- **MikroTik redundant WAN** — use the stick as an LTE backup/failover WAN behind a MikroTik
  router with a real SIM; validate APN, firewall and automatic failover.

---

## Backup & Recovery

A full kernel-level backup lets you restore the stick after a bad kernel, device-tree or
desktop experiment. It captures:

- GPT/partition table and protective MBR, plus eMMC boot partitions (`mmcblk0boot0/1`).
- `/boot` (`vmlinuz`, `dtbs/qcom/*`, `extlinux/`), `/proc/config.gz` and the active DTB.
- `dpkg --get-selections`, NetworkManager profiles, systemd units, `/usr/local/bin` helpers,
  and user desktop/config files.
- SHA-256 checksums.

The full raw eMMC image is large (~3.6 GiB raw, gzip-compressed ~1.3–1.8 GiB), so it is kept
**locally only** and is excluded from Git (see `.gitignore`). Small extracted artifacts can be
placed in `backup-artifacts/` — see [backup-artifacts/README.md](backup-artifacts/README.md).
Full backup, offline EDL dump and exact restore commands are in
[docs/05-backup-and-recovery.md](docs/05-backup-and-recovery.md).

> Take a fresh backup immediately before changing the kernel, device tree or OPP table, and
> verify the SHA-256 checksum before trusting it.

---

## Repository layout

```
openstick-headless-desktop/
├── README.md
├── CONTRIBUTING.md
├── LICENSE
├── .gitignore
├── docs/
│   ├── 01-flashing-debian.md
│   ├── 02-memory-and-desktop.md
│   ├── 03-network-apps.md
│   ├── 04-gpio-and-cpu.md
│   ├── 05-backup-and-recovery.md
│   ├── 06-lessons-and-gotchas.md
│   ├── 07-bluetooth-lotus-stories-router.md
│   ├── 08-bluetooth-manager.md
│   ├── 09-gps-manager.md
│   └── images/              # screenshots captured from the real device
├── scripts/                 # helper scripts used on the stick (+ README.md)
├── simulator/               # WSL2 hardware simulator for the yad managers (+ README.md)
└── backup-artifacts/        # local-only extracted backup artifacts (+ README.md)
```

---

## Contributing

Issues, board reports, sanitized logs and pull requests are welcome. Please read
[CONTRIBUTING.md](CONTRIBUTING.md) before opening an issue or PR, and never post personal
identifiers or credentials. Use placeholders such as `[YOUR_HOME_SSID]`,
`[YOUR_VNC_PASSWORD]`, `[YOUR_USER_PASSWORD]`, `[STICK_LAN_IP]`, `[HOST_USB_IP]` and
`[YOUR_GITHUB_USER]`.

## License

Released under the [MIT License](LICENSE) — © 2026 `[YOUR_GITHUB_USER]` / OpenStick Headless
Web Desktop contributors.
