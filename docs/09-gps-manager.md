# GPS Manager (2026-12-29)

The Quectel EC25 modem in the stick also exposes a GPS/location receiver
through ModemManager (`mmcli`). `scripts/gps_manager.py` is a single-file
Python 3 + `yad` GUI that reports modem and GPS/location status and toggles the
GPS receiver. It uses ModemManager (`mmcli`) only — no other interface is
touched. See [docs/03-network-apps.md](03-network-apps.md) for the LTE/SIM
Manager and [docs/08-bluetooth-manager.md](08-bluetooth-manager.md) for the
Bluetooth Manager.

## 1. Install and desktop launcher

```bash
scp scripts/gps_manager.py user@[STICK_LAN_IP]:/tmp/
ssh user@[STICK_LAN_IP] "sudo install -m 0644 /tmp/gps_manager.py /usr/local/lib/gps_manager.py"
ssh user@[STICK_LAN_IP] "printf '#!/bin/bash\\nexec python3 /usr/local/lib/gps_manager.py \"\\$@\"\\n' | sudo tee /usr/local/bin/gps-manager >/dev/null && sudo chmod 0755 /usr/local/bin/gps-manager"
```

Create `~/.local/share/applications/GPS Manager.desktop` (and copy it to
`~/Desktop/`), optionally add a `GPS Manager` item to
`~/.config/openbox/menu.xml` and the `.desktop` to `~/.config/tint2/tint2rc`.
Use icon `/usr/share/icons/breeze/devices/32/network-modem.svg`.
Run `xdg-desktop-menu forceupdate` and restart tint2 with the user's
`DISPLAY=:1 XAUTHORITY=/home/user/.Xauthority`.

## 2. GPS Manager GUI

Window title `GPS Manager`, `--text-info` view in a Monospace font,
auto-sized height (capped at 640 px so it fits the 1280x720 desktop above the
title bar and tint2 panel). Status shown:

- **`=== MODEM (ModemManager) ===`**: modem detected yes/no, manufacturer,
  model, firmware revision, IMEI, state, SIM status (present / not detected).
- **`=== GPS / LOCATION ===`**: GPS state (enabled / disabled / unsupported by
  this modem), location capabilities from `mmcli -m 0` (e.g.
  `gps-raw, gps-nmea, agps-msa, agps-msb`), enabled sources, and when GPS is
  enabled: latitude, longitude, altitude, speed, heading, date/time,
  satellites in view, OpenStreetMap and Google Maps links. While enabled
  without a fix it shows a "searching for satellites" hint.
- **Notes line**: GPS works without a SIM; assisted GPS (AGPS) needs mobile
  data.

The `mmcli --location-get` parser tolerates both the tuple format
(`(latitude, '23.81')`) and plain line formats, and falls back to printing the
raw location block if the format is not recognized.

| Button | Action |
|---|---|
| `Start GPS` | `sudo -n mmcli -m 0 --location-enable-gps` |
| `Stop GPS` | `sudo -n mmcli -m 0 --location-disable-gps` |
| `Refresh` | re-read modem and location status and redraw |
| `Close` | exit |

The Start/Stop result is shown in an info/error dialog.

## 3. Behaviour and edge cases

- **No-SIM safe**: works with a missing SIM (`state.nosim.json`, modem state
  `failed` / `sim-missing`). GPS itself needs no SIM; only assisted GPS (AGPS)
  requires mobile data.
- **Interface only**: only the modem/GPS interface (`mmcli`) is touched — no
  other network interface is modified. Without a modem, the status says so and
  Start/Stop explain that the Quectel EC25 modem is required.
- **GPS disabled**: shows the "Use 'Start GPS'..." hint instead of a raw
  `mmcli` error.
- **Source-specific flag fallback**: if the installed ModemManager rejects
  `--location-enable-gps` / `--location-disable-gps` (`unknown/invalid
  option`), the manager retries with the per-source flags
  `--location-enable-gps-raw` and `--location-enable-gps-nmea` (or the
  `--location-disable-...` equivalents) and reports both results.
- **Auto-sized window**: the status height is auto-sized up to 640 px so the
  window stays within the 1280x720 desktop area.

## 4. Yad caveats

- Use `--fontname=Monospace 9`, not `--font` (which opens a font-selection
  dialog).
- Avoid `&` in `--button=` labels (GTK treats it as a mnemonic and can render
  blank).
- Password/PIN fields need `--hide-text`; `--hide-input` is silently ignored by
  yad 0.40.
- Dynamic dialog text needs `--no-markup`, otherwise Pango markup parsing blanks
  text containing `&` or `<` (for example the map URLs).
- `--form` prints field values only for exit codes 0 and 2; pass
  `--always-print-result` when using other button codes and reading the output.

## 5. Verification status

- Verified in the WSL hardware simulator with real yad 0.40.0 at 1280x720:
  disabled status (shows the "Start GPS" hint, no raw mmcli error), Start GPS
  confirmation dialog, enabled status with the parsed fix
  (latitude/longitude/altitude/speed/heading/time/satellites/OSM + Google Maps
  links), enabled source `gps-nmea`, and the no-SIM state (`state.nosim.json`).
- Not yet verified: live stick hardware and a real satellite fix (the device
  was offline).

## 6. Rollback

```bash
rm -f ~/.local/share/applications/"GPS Manager.desktop" ~/Desktop/"GPS Manager.desktop"
sudo rm -f /usr/local/lib/gps_manager.py /usr/local/bin/gps-manager
sudo -n mmcli -m 0 --location-disable-gps
xdg-desktop-menu forceupdate
```
