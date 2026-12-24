# 03 — Network apps, browser, games, AI chat and LEDs

Everything here is layered on top of the desktop from
[docs/02-memory-and-desktop.md](02-memory-and-desktop.md). All GUI apps are `yad`
dialogs (GTK) or X apps launched on `DISPLAY=:1` — when starting them from an SSH
shell remember:

```bash
export DISPLAY=:1
export XAUTHORITY=/home/user/.Xauthority
# or run as user from the desktop / with DBUS_SESSION_BUS_ADDRESS from the openbox process
```

NetworkManager connections on the finished system (`nmcli con show`):

| Name | Type | Device | Notes |
|------|------|--------|-------|
| `usb1` | ethernet | usb1 | USB RNDIS gadget, stick = 192.168.5.1 |
| `usb` | ethernet | -- | second USB ethernet profile |
| `home-wifi` | wifi | wlan0 | saved home network (autoconnect, priority) |
| `hotspot` | wifi | -- | saved AP-mode profile, **autoconnect=no** |
| `lte` | gsm | -- | LTE profile for the internal modem, `gsm.auto-config=no` |
| `lo` | loopback | lo | |

---

## 1. Wi-Fi client setup

### 1.1 Join a network and save profiles

```bash
sudo nmcli device wifi list --rescan yes
sudo nmcli dev wifi connect "[YOUR_HOME_SSID]" name home-wifi password '<wifi-password>'
sudo nmcli connection modify home-wifi connection.autoconnect yes
sudo nmcli connection modify home-wifi connection.autoconnect-priority 10
```

Other saved profiles:

```bash
# a hotspot/AP profile that must never start by itself
sudo nmcli connection modify hotspot connection.autoconnect no

# inspect
nmcli -f NAME,TYPE,DEVICE,AUTOCONNECT con show
ip -4 addr show wlan0
```

After joining the home network the stick got `[STICK_LAN_IP]` by DHCP → the
desktop is then reachable at **http://[STICK_LAN_IP]:6080/vnc.html** (in addition
to the USB URL `http://192.168.5.1:6080/vnc.html`).

> If you are not near the saved home AP, the stick stays disconnected on wlan0;
> either join your own AP with the Wi-Fi Manager app, or use the USB RNDIS link
> (with the apt proxy trick from [docs/06-lessons-and-gotchas.md](06-lessons-and-gotchas.md)
> if you need internet for `apt`).

### 1.2 Smarter `wifi-watchdog`

The initial watchdog tried to bring `home-wifi` up unconditionally. The smarter
version (`/usr/local/lib/wifi-watchdog.sh`, run by `wifi-watchdog.service` every
30 s) only reconnects **when the AP is actually in range** and wlan0 is not
already connected (so it never kicks you off a network you joined manually):

```bash
#!/bin/bash
# Reconnect home-wifi only when its AP is actually in range, and only if
# wlan0 is not already connected to a user-selected network.
while true; do
  state=$(nmcli -t -f DEVICE,STATE device 2>/dev/null | grep '^wlan0:' | cut -d: -f2)
  if [ "$state" != "connected" ]; then
    if nmcli -t -f SSID dev wifi list 2>/dev/null | grep -qx '[YOUR_HOME_SSID]'; then
      nmcli connection up home-wifi >/dev/null 2>&1 || true
    fi
  fi
  sleep 30
done
```

`/etc/systemd/system/wifi-watchdog.service`:

```ini
[Unit]
Description=WiFi home-wifi reconnect watchdog
After=NetworkManager.service
Requires=NetworkManager.service

[Service]
ExecStart=/usr/local/lib/wifi-watchdog.sh
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now wifi-watchdog.service
```

Change `'[YOUR_HOME_SSID]'` and `home-wifi` in the script to match your own network.

---

## 2. Wi-Fi Manager app (scan / join any SSID)

`scripts/wifi_manager.py` is a yad + nmcli GUI installed as:

```bash
sudo install -m 0644 scripts/wifi_manager.py /usr/local/lib/wifi_manager.py
sudo tee /usr/local/bin/wifi-manager >/dev/null <<'EOF'
#!/usr/bin/env bash
exec python3 /usr/local/lib/wifi_manager.py "$@"
EOF
sudo chmod +x /usr/local/bin/wifi-manager
```

Desktop launcher `~/.local/share/applications/wifi-manager.desktop`
(copied to `~/Desktop`):

```ini
[Desktop Entry]
Type=Application
Name=Wi-Fi Manager
Comment=Manage Wi-Fi and network connections
Exec=wifi-manager
Icon=/usr/share/icons/hicolor/48x48/apps/nm-device-wireless.png
Terminal=false
Categories=Settings;Network;
```

It replaced `nm-applet` in the Openbox autostart (which saved ~47 MB RAM).

What it does:

- Shows `wlan0` state and a scan list (`nmcli -t -f IN-USE,SSID,SIGNAL,SECURITY
  dev wifi list --rescan yes`): SSID, signal %, ASCII bars, security, `[ACTIVE]`.
- **Join Network** — combo box of scanned SSIDs; if the network is secured it
  prompts for the password (hidden entry), then runs
  `sudo nmcli dev wifi connect <SSID> name wifi-<SSID> password ...` and sets
  `connection.autoconnect-priority 30` on success.
- **Saved Profiles** — combo of saved Wi-Fi profiles: **Activate**
  (`nmcli con up`) or **Forget** (`nmcli con delete`).
- **Disconnect** — `nmcli dev disconnect wlan0`.
- **Refresh** — rescan and redraw (status is also written to
  `/tmp/wifi-manager-status.txt`).
- **Advanced Editor** — launches `nm-connection-editor` for full profile editing.
- **Close**.

| Wi-Fi Manager | Join Wi-Fi Network dialog |
|---|---|
| ![Wi-Fi Manager scanning](images/verify_wifi_mgr.png) | ![Join dialog](images/verify_join_dialog.png) |

> Note: the root menu entry "Internet → Wi-Fi Manager" still calls
> `nm-connection-editor`; the desktop icon and panel launcher call `wifi-manager`.

---

## 3. LTE / SIM Manager app

`scripts/lte-manager.py` is installed directly as `/usr/local/bin/lte-manager`
(`sudo install -m 0755`). It uses **ModemManager** (`mmcli`) + **NetworkManager**
(`nmcli`) + `yad`.

What it shows:

- From `mmcli -m 0`: model, IMEI, state, fail reason, allowed/preferred modes.
- From `mmcli -m 0 --sim=0` (if present): SIM identifier, IMSI, ICCID, operator,
  SIM state, PIN state, EID.
- From `nmcli -g <prop> con show lte`: profile, state, `gsm.apn`,
  `connection.autoconnect`, `gsm.username`.
- `mmcli -m 0 --signal-get` when available.

Buttons:

| Button | Action |
|--------|--------|
| Connect LTE | `sudo nmcli con up lte` |
| Disconnect LTE | `sudo nmcli con down lte` |
| Set APN | prompts and runs `sudo nmcli con modify lte gsm.apn <apn>` |
| Autoconnect | toggles `connection.autoconnect` on `lte` |
| SIM PIN | `sudo mmcli -m 0 --sim=0 --pin=<pin>` (blank input sends `--pin=0` to clear) |
| Refresh / Close | redraw / exit |

State on this device (no SIM inserted):

- `gsm.auto-config=no` on the `lte` profile → **the APN must be set manually**
  (Set APN button) before connecting with a real SIM.
- Modem state is `failed`, fail reason `sim-missing`, IMEI is visible
  (`[REDACTED_IMEI]`), SIM section says "No SIM detected / SIM not ready".
- **End-to-end LTE data has not been tested** because no SIM was inserted.
  The UI and commands are exercised (dialog opens, fields read, no crashes),
  but a real connect with a carrier SIM remains unverified.

![LTE / SIM Manager with no SIM inserted](images/verify_lte3.png)

Desktop launcher `lte-manager.desktop`: `Exec=lte-manager`,
`Icon=/usr/share/icons/breeze/devices/32/network-modem.svg`, also in the Settings
submenu and the root menu.

---

## 4. Lightweight browsers: NetSurf (GTK) + Dillo

On 317 MiB RAM, Firefox/Chromium are not practical; NetSurf and Dillo were
chosen and verified rendering a local test page.

```bash
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  netsurf-gtk dillo
```

Launchers (`~/.local/share/applications/netsurf.desktop` and `dillo.desktop`,
copied to `~/Desktop`, added to tint2 and to the root menu "Internet" submenu).
The icons use **absolute Breeze SVG paths** (requires `librsvg2-common` for SVG
rendering in GTK):

```ini
[Desktop Entry]
Type=Application
Name=NetSurf Browser
Comment=Lightweight web browser (low RAM)
Exec=netsurf %U
Icon=/usr/share/icons/breeze/categories/32/applications-internet.svg
Terminal=false
Categories=Network;WebBrowser;
MimeType=text/html;text/plain;
```

```ini
[Desktop Entry]
Type=Application
Name=Dillo Browser
Comment=Ultra-lightweight web browser
Exec=dillo %U
Icon=/usr/share/icons/breeze/categories/32/applications-internet.svg
Terminal=false
Categories=Network;WebBrowser;
MimeType=text/html;text/plain;
```

Verification used a local page served on `127.0.0.1:8765`:

```bash
cd /tmp && nohup python3 -m http.server 8765 --bind 127.0.0.1 >/tmp/httpserver.log 2>&1 &
SDL_AUDIODRIVER=dummy timeout 6 netsurf http://127.0.0.1:8765/ >/tmp/netsurf.log 2>&1 &
timeout 6 dillo http://127.0.0.1:8765/ >/tmp/dillo.log 2>&1 &
scrot -o /tmp/verify_netsurf.png
scrot -o /tmp/verify_dillo.png
```

| NetSurf | Dillo |
|---|---|
| ![NetSurf](images/verify_netsurf.png) | ![Dillo](images/verify_dillo.png) |

---

## 5. Doom (Chocolate Doom 3.1.0 + Freedoom)

```bash
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  chocolate-doom freedoom
```

The Debian games binary is **`/usr/games/chocolate-doom`** (games dir is not in
PATH by default), and the stick has **no audio device**, so the wrapper forces
`SDL_AUDIODRIVER=dummy` and picks a Freedoom IWAD:

`/usr/local/bin/play-doom`:

```bash
#!/bin/bash
# Launch Chocolate Doom with the Freedoom IWAD (dummy audio - stick has no sound device)
IWAD=""
for w in /usr/share/games/doom/freedoom2.wad /usr/share/games/doom/freedoom1.wad /usr/share/doom/freedoom2.wad; do
  [ -f "$w" ] && IWAD="$w" && break
done
if [ -n "$IWAD" ]; then
  exec env SDL_AUDIODRIVER=dummy /usr/games/chocolate-doom -iwad "$IWAD"
else
  exec env SDL_AUDIODRIVER=dummy /usr/games/chocolate-doom
fi
```

```bash
sudo install -m 0755 play-doom /usr/local/bin/play-doom
```

`doom.desktop`: `Exec=/usr/local/bin/play-doom`,
`Icon=/usr/share/icons/io.github.freedoom.Phase2.png` (from the freedoom package).

> Always use the absolute `/usr/games/chocolate-doom` path — `chocolate-doom`
> alone is not found from launchers.

---

## 6. GTA 1997 DOS demo (DOSBox)

The 1997 GTA DOS demo is placed at `/home/user/games/gta/` with the game files
in `GTA8/GTADOS/DEMO8.EXE`. DOSBox runs it headlessly with dummy audio:

```bash
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends dosbox
```

`/usr/local/bin/play-gta`:

```bash
#!/bin/bash
# Launch GTA (1997 DOS demo) in DOSBox inside the VNC desktop
cd /home/user/games/gta || exit 1
exec env SDL_AUDIODRIVER=dummy dosbox \
  -c "mount c /home/user/games/gta" \
  -c "c:" \
  -c "cd GTA8\\GTADOS" \
  -c "cycles 20000" \
  -c "DEMO8.EXE"
```

`gta.desktop`: `Exec=/usr/local/bin/play-gta`, `Icon=dosbox`.

---

## 7. AI chat apps: Crush AI + aichat

### Crush AI

Installed from the official **ARM64 `.deb`** release:

```bash
sudo apt-get install -y ./crush_*_arm64.deb      # or: sudo dpkg -i ... && sudo apt-get -f install
```

`crush.desktop`: `Exec=lxterminal -e crush`,
`Icon=/usr/share/icons/breeze/apps/48/utilities-terminal.svg`.

### aichat 0.30.0

Installed as the **static musl binary** (`aarch64-unknown-linux-musl` release
asset from GitHub, version 0.30.0) at `/usr/local/bin/aichat`:

```bash
sudo install -m 0755 aichat-aarch64-unknown-linux-musl /usr/local/bin/aichat
aichat --version        # 0.30.0
```

`aichat.desktop`: `Exec=lxterminal -e aichat`,
`Icon=/usr/share/icons/breeze/apps/48/utilities-terminal.svg`.

Both are terminal apps opened inside LXTerminal from the desktop icon, the tint2
panel and the root menu ("AI Chat (aichat)"). They need an API key configured on
first run; configure them yourself (nothing secret is included in this repo).

---

## 8. Status LEDs

Three LEDs exist under `/sys/class/leds/`:

| LED | GPIO | Boot trigger (`led-config.sh`) | Meaning |
|-----|------|-------------------------------|---------|
| `red:power` | 72 | `default-on` | solid = powered |
| `green:wlan` | 71 | `phy0assoc` | Wi-Fi link/association (falls back here because the `netdev` `device_name` attribute is absent on this kernel) |
| `blue:wan` | 73 | `heartbeat` | WAN/USB activity (heartbeat; will track LTE when a SIM is added) |

`/usr/local/lib/led-config.sh` loads `ledtrig-netdev`, sets `netdev` on
`green:wlan`/`blue:wan` only if `device_name` exists, and otherwise uses the
fallback triggers above. It is run at boot by `usb-leds.service`:

```ini
[Unit]
Description=Configure OpenStick status LEDs
After=systemd-udev-settle.service
Wants=systemd-udev-settle.service

[Service]
Type=oneshot
ExecStart=/usr/local/lib/led-config.sh
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
```

### `led-mode` — switch modes at runtime

`/usr/local/bin/led-mode` (called by the **LEDs** submenu):

| Mode | red:power | green:wlan | blue:wan |
|------|-----------|------------|----------|
| `auto` (default) | runs `/usr/local/lib/led-config.sh` → `default-on` | `phy0assoc` | `heartbeat` |
| `traffic` | `default-on` | `phy0tx` | `timer` |
| `power` | `default-on` | `none`, brightness 0 | `none`, brightness 0 |
| `off` | `none`, 0 | `none`, 0 | `none`, 0 |
| `test` | runs `sudo led-test -i 0.3 -c 5` (red → green → blue) | | |

```bash
led-mode auto|traffic|power|off|test
```

### `led-test` — sequential flasher

`/usr/local/bin/led-test` blinks **Red (72) → Green (71) → Blue (73)**
sequentially (auto-elevates with `sudo`).

```bash
led-test              # infinite, 0.5 s interval
led-test 0.3 5        # 5 cycles at 0.3 s
led-test -i 0.2 -c 10 # same, with flags
led-test --help
```

`ledtest.desktop` (desktop icon "LED Test"): `Exec=lxterminal -e sudo led-test`.

---

## 9. Homebrew ROMs and emulators

### 9.1 Install emulators

```bash
# contrib must be enabled for gnuboy-sdl
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  stella gnuboy-sdl python3-tk xdg-utils
```

- **Stella 7.0** (Atari 2600) — `Exec=stella %F`,
  `Icon=/usr/share/icons/hicolor/48x48/apps/stella.png`.
- **gnuboy-sdl** (Game Boy / Game Boy Color) — the Debian package installs the
  binary as **`/usr/games/sdlgnuboy`** and ships no icon, so the launcher must
  use the absolute path and a generic games icon:

```ini
[Desktop Entry]
Type=Application
Name=Gnuboy (Game Boy)
Comment=Game Boy / Game Boy Color emulator
Exec=/usr/games/sdlgnuboy %F
Icon=/usr/share/icons/breeze/categories/32/applications-games.svg
Terminal=false
Categories=Game;Emulator;
```

ROM folders: `/home/user/ROMs/atari2600/` and `/home/user/ROMs/gameboy/`.

### 9.2 ROMs

**12 homebrew Atari 2600 ROMs** from the `retrobrews/atari2600-games` GitHub
repository → `/home/user/ROMs/atari2600/`:

| File | File |
|------|------|
| `halo2600.bin` | `anguna.bin` |
| `thrust.bin` | `jammed.bin` |
| `flappy_the_duck.bin` | `solarplexus.bin` |
| `stardust.bin` | `bitquest.bin` |
| `turtlebay.bin` | `winterfortress.bin` |
| `dkarcade2600.bin` | `roboninjaclimb.bin` |

**3 open-source Game Boy ROMs** → `/home/user/ROMs/gameboy/`:

| File | Source repo |
|------|-------------|
| `flappyboy.gb` | `bitnenfer/FlappyBoy` |
| `play_minesweep.gb` | `lancekindle/minesweepGB` |
| `gbsnake.gb` | `brovador/GBsnake` |

All are free homebrew/open-source ROMs (no commercial ROMs are included or
linked here). They were downloaded from the projects' GitHub zips.

| Stella 7.0 running `halo2600.bin` | gnuboy-sdl running FlappyBoy |
|---|---|
| ![Stella](images/verify_stella2.png) | ![gnuboy](images/verify_gnuboy.png) |

### 9.3 Notes

- Audio is disabled (`SDL_AUDIODRIVER=dummy`) for emulators on this stick — there
  is no sound device.
- From SSH with no desktop session, launch them as `user` with
  `DISPLAY=:1 XAUTHORITY=/home/user/.Xauthority`, e.g.:
  `DISPLAY=:1 XAUTHORITY=/home/user/.Xauthority SDL_AUDIODRIVER=dummy stella /home/user/ROMs/atari2600/halo2600.bin`

Next: [docs/04-gpio-and-cpu.md](04-gpio-and-cpu.md).
