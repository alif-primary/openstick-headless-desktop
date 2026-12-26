# Bluetooth, Lotus, TinyStories & Router Web Admin (2026-12-25)

Additions verified on the real stick (batched SSH, no reboot/flash).
Baseline: 317 MiB RAM (~161–188 MiB available afterwards), disk 84%
(532 MiB free — watch this before adding more).

## Bluetooth (earbuds / tethering)

- Modules `btqcomsmd`, `btqca`, `wcn36xx` loaded; `/sys/class/bluetooth/hci0`
  enumerates (`[REDACTED_BT_MAC]`, SMD bus, WCNSS 1.5).
- BlueZ 5.82 + BlueALSA (`bluealsa -S -p a2dp-source -p a2dp-sink`) active.
- `bluetoothctl`: Powered: yes, Pairable: yes (set at runtime — re-apply after
  reboot), Discoverable: no.
- RAM delta measured: 0 MiB. **Unverified:** actual earbud pairing/A2DP playback
  (no earbuds present during this session).

## Watchdog race-fix verified

`/usr/local/lib/wifi-watchdog.sh` only reconnects `home-wifi` when
`nmcli` device state is exactly `disconnected` (not connecting/checking).
- current sha256 `85a9a640…c24`
- backup `/usr/local/lib/wifi-watchdog.sh.bak-racefix` sha256 `0fbb6c1d…e88`
- service active after restart.

## TinyStories offline AI (llama2.c)

Layout (kept from earlier session):
- `/home/user/llm/stories15M.bin` (60,816,028 B, sha256 `cd590644…f49a`)
- `/home/user/llm/tokenizer.bin` (433,869 B, sha256 `50a52ef8…e361`)
- `/usr/local/bin/llama2-story` (73,472 B, sha256 `85582aac…1b16`)
- `/usr/local/bin/tell-story` — CLI wrapper (temp 0.8, 120 steps)
- `/usr/local/bin/story-time` — yad GUI (form → progress → text dialog)

Verified generation (seed 42, temp 0.8, 120 steps):
`Once upon a time, there was a little boy named Timmy…` — 9.46 tok/s,
13.1 s, RSS 63 MiB (`ru_maxrss` 64,468 KB). GUI clicks not exercised.

## Lotus: The Ultimate Challenge (DOSBox demo)

- Files: `~/games/lotus-the-ultimate-challenge/` (`LOTUS.BAT`, `LOTUS/LOTUS.EXE`)
- Wrapper `/usr/local/bin/play-lotus`, cycles tuned 20000 → 10000
  (backup `.bak-s2` sha256 `bc1b8bb2…2905`, current `61a3a220…1ab`)
- Verified: DOSBox boots to the Magnetic Fields splash
  (`~/Pictures/lotus-smoke.png`). Driving/race not exercised.
- Desktop: `Play Lotus.desktop`, tint2 launcher, Openbox menu entry.

## Router web admin (kstick-router, LuCI-like)

Cross-compiled on PC with Go 1.26.12 (`GOOS=linux GOARCH=arm64 CGO_ENABLED=0`),
deployed **manually — never run upstream `kstick.sh install`** (it clobbers
existing profiles/desktop):
- `/usr/local/lib/kstick-router/router-webui` — 12,714,146 B, ELF64 AArch64,
  sha256 `738825f1…fe417`
- `web/` classic UI (index/app.js/style.css), `router.json` (mode `client`,
  SSID copied **without PSK**, `wan.order: ["wwan0","usb0"]`,
  `bluetooth.enabled: true` — the default `false` would `rmmod btqcomsmd`),
  self-signed TLS in `tls/`
- `/etc/systemd/system/kstick-router.service` — `MemoryMax=128M`,
  `GOMEMLIMIT=40MiB`, ~10.3 MiB RAM in practice
- Listens **only** on `192.168.5.1:8443` (HTTPS, no port-forward, no :80).
  Auth = PAM (`user`), session cookie + CSRF, 5-fail lockout.
  Verified: `GET /` 200, login/session/logout 200, NM profiles unchanged.
- Coverage honesty: `wan-failover` / `router-firewall` / `router-dnsmasq` /
  `kstick-smsgw` units were **not** deployed — failover order is declared in
  config (`GET /api/wan`) but not yet enforced by a daemon. Write APIs untested.

Rollback:
```
sudo systemctl disable --now kstick-router
sudo rm -rf /usr/local/lib/kstick-router /etc/systemd/system/kstick-router.service
sudo systemctl daemon-reload
```

## Network Admin desktop icon

`~/Desktop/Network-Admin.desktop` (+ applications copy) and Openbox menu item →
`xdg-open https://192.168.5.1:8443/` (menu backup `menu.xml.bak-s4`;
screenshot `~/Pictures/desktop-s4.png`).
Caveat: default browser is Dillo, which likely cannot render the router SPA —
use a PC browser at the same URL.

## Research: new hardware utilisation (next candidates)

- **GPIO119 `esim1_en` SIM-switch fix** — some batches report `sim-missing`
  with a SIM inserted because the physical SIM switch is off by default;
  drive GPIO119 high before ModemManager in a oneshot service. Zero hardware
  cost; try first when a SIM is available. Related: GPIO50 SIM hotplug,
  GPIO107 reset button, GPIO2 SMS LED. (openstick.org HMUF02 known-problems)
- **CDC-ACM gadget rescue serial** (`ttyGS0`) next to ECM/RNDIS, and a
  mass-storage LUN — runtime-test first (HID gadget boot-break lesson).
- **External LTE antenna**: IPEX pigtail soldered to the antenna feed pad,
  community-reported +15–20 dBm RSRP.
- **USB host mode** (`echo host > …/78d9000.usb/ci_hdrc.0/role`, powered
  OTG Y-cable mandatory): RTL-SDR ADS-B is proven on MSM8916 (readsb/tar1090);
  a USB-GNSS puck would give real satellite GPS (onboard modem GNSS has no
  antenna pad populated); USB audio dongle gives analog out.
- **SMS→Telegram gateway** via ModemManager (mmcli polling) once a SIM works.
- Sibling board JZ08C has a color LCD + battery — HMUF02 has no display
  connector/pads; don't bodge MIPI, use a JZ08C for a standalone deck.

## Still unverified / blockers

- No SIM: LTE data, USSD (`AT+CUSD=1` via mmcli), SMS, GPIO119 fix untested.
- No BT earbuds: pairing/A2DP untested.
- Lotus driving, story-time GUI clicks, router write APIs untested.
- Full GTA 1997 DOS files unavailable (official demo installed instead).
