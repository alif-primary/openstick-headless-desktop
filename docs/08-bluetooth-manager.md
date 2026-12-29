# Bluetooth Manager & Headless Pairing (2026-12-26)

The MSM8916 WCNSS Bluetooth radio is exposed over SMD (`btqcomsmd`, `btqca`, `wcn36xx`).
BlueZ 5.82 and BlueALSA 4.3.1 (`bluealsa -S -p a2dp-source -p a2dp-sink`,
`bluealsa-aplay -S`) are active. `alsa-utils` (`aplay`) is installed for A2DP test tones.

Verified on the live stick: `hci0` = `[REDACTED_BT_MAC]` (SMD, Qualcomm WCNSS 1.5,
BT 4.0), controller alias `openstick-debian`, A2DP source + sink + AVRCP endpoints
registered, ~0 MiB RAM delta.

## 1. Boot persistence and headless pairing agent

Runtime settings are not persisted by BlueZ across reboots, and BlueZ refuses
unattended pairing without a registered agent. Four small pieces make Bluetooth
ready on every boot:

| File | Purpose |
|---|---|
| `/etc/modules-load.d/wcnss-bt.conf` | `btqcomsmd` and `wcn36xx` (pulls `btqca`, `wcnss_ctrl`, `qcom_wcnss_pil`) |
| `/etc/bluetooth/main.conf` | `[General] Pairable = true`, `AlwaysPairable = true`, `DiscoverableTimeout = 180` |
| `/etc/systemd/system/openstick-bt-setup.service` | oneshot: `power on`, `pairable on`, `discoverable-timeout 180`; enabled |
| `/etc/systemd/system/openstick-bt-agent.service` + `/usr/local/lib/bt-agent.py` | keeps `bluetoothctl --agent NoInputNoOutput` alive as root (Just Works pairing, no passkey prompt on the stick); enabled, `Restart=on-failure` |

Also `usermod -aG audio user` lets `user` talk to `org.bluealsa` on the system
D-Bus; BlueALSA CLI queries from the GUI still use `sudo -n` to work in the
current X session. Backup of the original config:
`/etc/bluetooth/main.conf.bak-openstick`.

Note: `Discoverable` is **off** by default (and BlueZ drops `Connectable` with it).
Use the GUI `Discover` button (or `bluetoothctl discoverable on`) when pairing;
discoverability times out after 180 s.

## 2. Bluetooth Manager GUI

Single-file Python 3 + `yad`, following the same pattern as the Wi-Fi and
LTE/SIM managers. Bluetooth data and settings only — no other interface.

Install:

```bash
scp scripts/bt_manager.py user@[STICK_LAN_IP]:/tmp/
ssh user@[STICK_LAN_IP] "sudo install -m 0644 /tmp/bt_manager.py /usr/local/lib/bt_manager.py"
ssh user@[STICK_LAN_IP] "printf '#!/bin/bash\\nexec python3 /usr/local/lib/bt_manager.py \"\\$@\"\\n' | sudo tee /usr/local/bin/bluetooth-manager >/dev/null && sudo chmod 0755 /usr/local/bin/bluetooth-manager"
```

Create `~/.local/share/applications/Bluetooth Manager.desktop` (and copy to
`~/Desktop/`), add a `Bluetooth Manager` item to `~/.config/openbox/menu.xml`,
and add the `.desktop` to `~/.config/tint2/tint2rc`. Use icon
`/usr/share/icons/breeze/preferences/32/preferences-system-bluetooth.svg`.
Run `xdg-desktop-menu forceupdate` and restart tint2 with the user's
`DISPLAY=:1 XAUTHORITY=/home/user/.Xauthority`.

Status shown: controller alias/address/class/power/connectable/discoverable
(+timeout)/pairable (+timeout)/modalias/roles/BlueZ version, paired devices
(alias, paired/trusted/connected/blocked, audio services, RSSI), BlueALSA PCMs,
`aplay` presence, and active state of all five Bluetooth units.

| Button | Action |
|---|---|
| `Power On` / `Power Off` | `bluetoothctl power on|off` |
| `Discover` | set discoverable + pairable timeouts (yad form), then `pairable on`, `discoverable on` |
| `Scan/Pair` | 8 s `bluetoothctl scan on`, pick discovered/paired device, `pair` → `trust` → `connect` |
| `Connect` / `Disconnect` / `Remove` | act on a paired device (`bluetoothctl`) |
| `Settings` | per-device form: alias (`set-alias`), `trust`/`untrust`, `block`/`unblock` |
| `Tone` | generate a 2 s / 440 Hz WAV and play to a paired A2DP sink via `sudo aplay -D bluealsa:DEV=<MAC>,PROFILE=a2dp` |
| `Refresh` / `Close` | redraw / exit |

Yad 0.40 caveats: `--font` opens a font-selection dialog; use
`--fontname=Monospace 9`. Avoid `&` in `--button=` labels (GTK treats it as a
mnemonic and can render blank). Dynamic dialog text needs `--no-markup`
(paired device names can contain `&` or `<`). `--form` prints field values
only for exit codes 0 and 2 unless `--always-print-result` is passed.

## 3. Audio notes

There is **no hardware soundcard** (`no soundcards`). `bluealsa-aplay -S` has no
local ALSA PCM to capture, so incoming A2DP sink audio has no speaker output.
Outgoing A2DP *source* playback to a paired headset or laptop speaker works via
the BlueALSA ALSA plugin (`aplay -D bluealsa:DEV=<MAC>,PROFILE=a2dp`), as used by
the `Tone` button. `bluealsa-aplay -L` / `-l` must be run as root (or group
`audio`) because of `/usr/share/dbus-1/system.d/bluealsa.conf`.

## 4. Diagnosing pairing failures

- Phone says **"Pairing code wrong"** or stick logs
  `auth failed with status 0x05 (Authentication Failed)`:
  - Check `bluetoothctl show` → `Discoverable: yes` (otherwise `Connectable: no`
    and the phone cannot complete pairing).
  - Check `systemctl is-active openstick-bt-agent` and
    `journalctl -u openstick-bt-agent -n 30` for `Agent registered` /
    `Default agent request successful`. `NoInputNoOutput` means Just Works —
    **no 6-digit code should be required**.
  - Capture HCI traffic if needed: `sudo btmon -w /tmp/btpair.pcapng` while
    attempting pairing, then inspect with `btmon -r /tmp/btpair.pcapng`.
- `Device <MAC> not available`: device not in range or not in pairing mode;
  run `Scan/Pair` first.
- `Failed to register agent object`: agent must run as root (systemd unit does).

## 5. Verification status

- Verified: services active, `hci0` up, `Pairable: yes`, `Discoverable: yes`
  when requested, GUI compiled (`py_compile`), launched on `:1`, all status
  sections and 11 buttons rendered correctly (see `docs/images/verify_bt_manager.png`),
  `aplay` installed, status_text() smoke test clean.
- Not yet verified end-to-end: actual phone/headset pairing and A2DP playback
  need a real remote device to accept Just Works pairing.

## 6. Rollback

```bash
sudo systemctl disable --now openstick-bt-agent openstick-bt-setup
sudo rm -f /etc/systemd/system/openstick-bt-agent.service /etc/systemd/system/openstick-bt-setup.service /etc/modules-load.d/wcnss-bt.conf /usr/local/lib/bt-agent.py /usr/local/lib/bt_manager.py /usr/local/bin/bluetooth-manager
sudo cp /etc/bluetooth/main.conf.bak-openstick /etc/bluetooth/main.conf
sudo systemctl daemon-reload
```

Next: [docs/09-gps-manager.md](09-gps-manager.md).
