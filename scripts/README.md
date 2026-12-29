# Helper Scripts

These are the exact scripts used to build and customize the OpenStick web desktop.
They are provided as reference/templates — review paths and credentials before running.

| Script | Install location on stick | Purpose |
|---|---|---|
| `add_settings_wifi_games.sh` | Run from `/tmp` via `sudo bash` | Installs `obconf`, `lxappearance`, `lxrandr`, `network-manager-gnome`, `stella`, `gnuboy-sdl`, creates the Openbox Settings pipe menu, Wi-Fi Manager and emulator launchers, ROM folders. Safe to run as root (re-execs as `user`). |
| `wifi_manager.py` | `/usr/local/lib/wifi_manager.py` + wrapper `/usr/local/bin/wifi-manager` | yad + nmcli/iw GUI (Wi-Fi / `wlan0` only): full interface + active link + scan + saved profile details; join, activate/forget, disconnect, radio toggle, autoconnect, priority, advanced editor. |
| `lte-manager.py` | `/usr/local/bin/lte-manager` | yad + mmcli/nmcli GUI (modem/LTE only): full modem/SIM/signal/`lte` profile data; connect/disconnect, APN + Auto APN from operator scan/MBPI DB, allowed mode, autoconnect, SIM PIN, generic USSD. |
| `gpio_manager.py` | `/usr/local/lib/gpio_manager.py` + sudo wrapper `/usr/local/bin/gpio-manager` | libgpiod v2 + yad GUI: inspects gpiochip0/1/2, protects kernel-owned lines, reads inputs and drives free outputs. |
| `bt_manager.py` | `/usr/local/lib/bt_manager.py` + wrapper `/usr/local/bin/bluetooth-manager` | yad + bluetoothctl/BlueALSA GUI (Bluetooth only): controller, paired devices, BlueALSA PCMs and unit states; power, pair/discover, scan/pair, connect/disconnect/remove, per-device settings, A2DP test tone. |
| `bt-agent.py` | `/usr/local/lib/bt-agent.py` + `openstick-bt-agent.service` | Keeps a root `NoInputNoOutput` BlueZ agent alive for headless Just Works pairing across reboots. |
| `gps_manager.py` | `/usr/local/lib/gps_manager.py` + wrapper `/usr/local/bin/gps-manager` | yad + mmcli GUI (modem/GPS only): modem + GPS status, fix coordinates/altitude/speed/heading/time/satellites, map links; Start GPS / Stop GPS (with source-specific flag fallback), Refresh, Close; no-SIM safe. |
| `filedrop.py` | `/usr/local/lib/filedrop.py` + `openstick-filedrop.service` (port 8088) | Lightweight stdlib web app to move music/video/text between stick, computer, and phone (upload/download + quick text notes). Token-protected via `/etc/openstick-filedrop.env`. |
| `cpu_mode.sh` | `/usr/local/bin/cpu-mode` | Toggles `performance` (998.4 MHz max stock OPP) vs `balanced` (`schedutil`). Also installed as `cpu-perf.service`. |
| `modernize.sh` | Run from `/tmp` | Modern desktop theme: wallpaper, GTK/Breeze icons, custom Openbox theme, tint2 panel, tidy icon grid. Expects `/tmp/gpio_manager.py` and `/tmp/wallpaper_modern.png` staged first. |
| `gen_wallpaper.py` | Optional (run on PC with Pillow) | Generates the dark aurora/grid/ribbon 1280x720 wallpaper. Edit the output path for your PC before running. |
| `portrait_mode.sh` | `/usr/local/bin/portrait-mode` | Toggles the desktop between landscape (1280x720) and portrait (720x1280) with `xrandr` on the TigerVNC display `:1`; re-queries to verify each change. When the X server rejects `--rotate`, falls back to a mode-set in either direction (720x1280 for portrait, 1280x720 for landscape). Installed by `install_portrait_mode.sh` (adds launcher + Openbox root-menu item). |

## Typical deployment pattern

```bash
# From the PC that can reach the stick over USB RNDIS
scp scripts/<file> user@192.168.5.1:/tmp/
ssh user@192.168.5.1 "sudo bash /tmp/add_settings_wifi_games.sh"
```

See `docs/02-memory-and-desktop.md`, `docs/03-network-apps.md`, `docs/04-gpio-and-cpu.md`, `docs/07-bluetooth-lotus-stories-router.md`, `docs/08-bluetooth-manager.md`, and `docs/09-gps-manager.md` for full install and service setup instructions.
