# 06 — Lessons learned and gotchas

Every one of these bit during the real build. Read this before flashing or
tinkering; most "mysterious failures" on this stick are one of these.

---

## 1. HID gadget: runtime-only works, at boot it breaks the boot

- **What worked:** switching the USB gadget to include a HID function (so the
  stick could act as a keyboard/mouse to a host) **at runtime** after Linux had
  booted and the desktop was up.
- **What broke:** configuring the **HID gadget at boot** (in the USB gadget
  startup path) made the device fail to boot / fail to come up properly — it
  stopped being reachable as expected over USB.
- **Rule:** keep the USB gadget configuration as shipped (RNDIS/ADB/etc. as
  delivered). **Do not re-enable HID at boot without isolating the change**
  (e.g. test a runtime-only script that can be disabled from SSH, and be ready to
  recover via EDL / the 1-Click installer). If you experiment, do it only after
  the backup in [docs/05-backup-and-recovery.md](05-backup-and-recovery.md).

---

## 2. EDL reset: "Sector size in XML 4096 does not match disk sector size 512"

- **Symptom:** after a flash or dump operation, an EDL reset/reboot command fails
  with:
  `Sector size in XML 4096 does not match disk sector size 512`
- **Cause:** quirk of the EDL/Firehose interaction on this stick during the reset
  path (the tool expects 4096-byte sector XML while the eMMC reports 512).
- **Fix:** **physically power-cycle the stick** — unplug it from USB, wait a few
  seconds, plug it back in (or re-enter EDL with the pinhole hold). Do not keep
  retrying the reset command.
- **Rule:** treat this message as "operation is probably fine, but the analog
  reset is unsupported — unplug/replug".

---

## 3. PowerShell pipeline mangles `y` answers for interactive prompts

- **Symptom:** feeding answers to the OpenStick 1-Click installer (or another
  `.cmd`/batch prompt) with a PowerShell pipeline like `echo y | install.cmd`
  results in garbage, a hang, or the installer seeing something other than `y`.
- **Cause:** PowerShell pipeline encodes objects/strings through its own
  formatting/encoding when the native command is a batch file; the input arrives
  mangled. (The classic "`y` turns into `ÿ` / gets a newline/encoding prefix".)
- **Fix:** use **`cmd.exe` with a file redirect**:

```bat
:: answers.txt — one answer per line, in prompt order
y

install.cmd < answers.txt
```

- **Rule:** never drive interactive Windows console tools from a PowerShell
  pipeline — run `cmd /c ... < answers.txt` or type them by hand.

---

## 4. UTF-8 BOM from PowerShell `Set-Content` breaks Linux shebangs

- **Symptom:** a script copied to the stick fails with `bad interpreter` /
  `cannot execute: required file not found`, or bash complains about the first
  line, even though `#!/usr/bin/env bash` looks correct.
- **Cause:** Windows PowerShell 5.1 `Set-Content`/`Out-File -Encoding UTF8`
  writes a **UTF-8 BOM** (`EF BB BF`) at the start. On Linux the first bytes
  become `\xEF\xBB\xBF#!`, so the kernel does not recognize `#!` and the
  shebang breaks.
- **Fix:** write files **without BOM** (UTF-8 plain). Check on the stick:

```bash
head -c 3 script.sh | xxd        # must NOT be efbbbf
sed -i '1s/^\xEF\xBB\xBF//' script.sh   # strip if found
```

- On Windows use a method that emits no BOM (Python `open(..., 'wb')`, VS Code
  "UTF-8" not "UTF-8 with BOM", or `[IO.File]::WriteAllText` with
  `New-Object System.Text.UTF8Encoding($false)`).

---

## 5. CRLF line endings break commands (and `sed` paths)

- **Symptom:** `bash: ./script.sh: /bin/bash^M: bad interpreter`; `sed` commands
  that target a path/string don't match even though the text is visibly there;
  a stray `autostart\r` file appears.
- **Cause:** editing/pushing files from Windows adds `\r\n` (CRLF). Linux tools
  see the `\r` as part of the last token/line.
- **Fix:** convert to LF:

```bash
sed -i 's/\r$//' file.sh          # or: dos2unix file.sh
file file.sh                     # should say "shell script" not "with CRLF line terminators"
```

- **Rule:** all scripts, configs and docs for the stick must be **LF**. This
  repository is LF-only. (When copying from Windows, verify with `file` or
  `grep -c $'\r' file` → 0.)

---

## 6. `sudo` drops `XAUTHORITY` (and `DISPLAY`)

- **Symptom:** launching `yad`, `scrot`, `openbox --reconfigure`, etc. from SSH
  fails with `cannot open display: :1` or GTK warnings; it works as `user` but
  not with `sudo`.
- **Cause:** `sudo` resets the environment, including `XAUTHORITY` (X cookie) and
  often `DISPLAY`. X for the VNC session is `:1` with authority at
  `/home/user/.Xauthority`.
- **Fix:** pass them explicitly:

```bash
DISPLAY=:1 XAUTHORITY=/home/user/.Xauthority yad --info --text="hello"
# or export them for the shell:
export DISPLAY=:1
export XAUTHORITY=/home/user/.Xauthority
```

  For DBus-aware apps also grab the session bus from the running openbox
  process:

```bash
export DBUS_SESSION_BUS_ADDRESS="$(tr '\0' '\n' < /proc/$(pgrep -u user -x openbox | head -1)/environ | grep '^DBUS_SESSION_BUS_ADDRESS=' | cut -d= -f2-)"
```

- **Better rule:** run GUI apps (`yad`, `scrot`, emulators) as **`user`**, not
  with `sudo`. Only the privileged action itself (e.g. `nmcli`, sysfs writes) is
  called with `sudo` from inside the app.

---

## 7. `apt` through the USB RNDIS link when the Wi-Fi AP is out of range

If the stick is not near the saved Wi-Fi AP, it has no internet on `wlan0`, and
`apt-get update` fails. The USB RNDIS link (`192.168.5.1` ↔ PC `192.168.5.x`)
still works, so you can run an HTTP proxy on the PC and point `apt` at it.

1. On the PC, find its address on the USB adapter (`ipconfig` →
   e.g. `[HOST_USB_IP]`; the stick can also see it with `ip neigh`/`ip route`).
2. Start an HTTP proxy on the PC listening on that IP, port 8080. A tiny
   forwarding proxy was used (`http_proxy.py`, ~1.6 KB Python); any PC-side HTTP
   proxy works.
3. On the stick create an apt-only proxy config:

```bash
printf 'Acquire::http::Proxy "http://[HOST_USB_IP]:8080";\n' | \
  sudo tee /etc/apt/apt.conf.d/99usbproxy
sudo apt-get update
```

4. Remove it when done (so apt doesn't try a dead proxy when on Wi-Fi):

```bash
sudo rm /etc/apt/apt.conf.d/99usbproxy
```

- **Rule:** it's fine to leave the file while developing over USB; just delete it
  before switching to Wi-Fi-only use. The IP `[HOST_USB_IP]` is the PC's USB IP
  for that session — check yours.

---

## 8. Desktop launcher icons: absolute paths + `librsvg2-common`

- **Symptom:** `.desktop` launchers on the desktop/panel show a generic or
  missing icon; GTK apps don't show theme icons; SVG icons render as blanks.
- **Cause:**
  1. `xdg`/PCManFM/tint2 may not resolve bare icon names reliably in this lean
     Openbox setup — **absolute paths** to the icon file work.
  2. Without **`librsvg2-common`** (the gdk-pixbuf SVG loader), GTK cannot load
     SVG icons at all — Breeze icons are SVGs.
- **Fix:**

```bash
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  librsvg2-common breeze-icon-theme
```

  and set icon paths absolutely in `.desktop` files, e.g.:

```ini
Icon=/usr/share/icons/breeze/apps/48/utilities-terminal.svg
Icon=/usr/share/icons/breeze/categories/32/applications-internet.svg
```

  After editing, refresh:

```bash
gtk-update-icon-cache -f /usr/share/icons/breeze 2>/dev/null || true
update-desktop-database ~/.local/share/applications 2>/dev/null || true
xdg-desktop-menu forceupdate || true
```

  Check whether an icon name resolves (needs `gir1.2-gtk-3.0` + python3-gi):
  `Gtk.IconTheme.get_default().lookup_icon('applications-internet', 48, 0)`.

---

## 9. Openbox `menu.xml`: insert pipe-menus before the LAST `</menu>`

- **Symptom:** the Settings submenu doesn't appear, or the menu breaks / entries
  land at the wrong level.
- **Cause:** `menu.xml` has nested `<menu>` elements, so the first `</menu>` is
  not the end of the root menu. Inserting before `</openbox_menu>` (outside the
  root menu) puts the entry at the wrong XML level; inserting after the closing
  tag breaks XML.
- **Fix:** find the **last** `</menu>` line and insert before it (this is what
  `scripts/add_settings_wifi_games.sh` does):

```bash
LAST_CLOSE=$(grep -n '</menu>' ~/.config/openbox/menu.xml | tail -n 1 | cut -d: -f1)
sed -i "${LAST_CLOSE}s|^|  <menu id=\"settings-menu\" label=\"Settings\" execute=\"$HOME/.config/openbox/pipemenus/settings-menu.sh\" />\n|" ~/.config/openbox/menu.xml
```

- Validate pipe-menu XML before reconfigure:

```bash
DISPLAY=:1 ~/.config/openbox/pipemenus/settings-menu.sh | python3 -c \
  'import sys,xml.etree.ElementTree as E; r=E.parse(sys.stdin).getroot(); print("OK", r.tag)'
```

- Back up `menu.xml` before editing, and run `openbox --reconfigure`.

---

## 10. No RTC battery → sync the clock before `apt`

- **Symptom:** after every cold boot, `apt-get update` fails with TLS/certificate
  or "Release file ... is not valid yet"/signature errors; `date` shows a wrong
  year/time.
- **Cause:** the stick has **no RTC coin battery**; the clock resets on power
  loss until NTP catches up. OpenStick Debian has `systemd-timesyncd` enabled
  (`sysinit.target.wants/systemd-timesyncd.service`) but it may need a kick.
- **Fix:**

```bash
sudo systemctl restart systemd-timesyncd
timedatectl status        # "System clock synchronized: yes"
```

  Then run `apt`. Repeat after every cold power-up if the time is off.

---

## 11. Optional: `websearch.provider=tinyfish` workaround (not needed for end users)

- During development the tooling's web search needed a workaround:
  `websearch.provider=tinyfish` in the local agent/tool config.
- **This is not needed to use the OpenStick web desktop** and nothing in the
  device or this repo depends on it. Mentioned only for completeness if you
  reproduce the exact dev setup.

---

## Quick checklist of "before you run anything"

1. Clock synced? (`timedatectl`) — no RTC.
2. Files LF and **no BOM**? (`file`, `head -c 3 | xxd`)
3. Running X stuff as `user` with `DISPLAY=:1 XAUTHORITY=/home/user/.Xauthority`
   (and `DBUS_SESSION_BUS_ADDRESS` if it needs the session bus)?
4. Interactive Windows prompts driven from `cmd.exe` with `< answers.txt`?
5. EDL acting weird after reset? → unplug/replug physically.
6. Modified `menu.xml`? → insert before the last `</menu>`, validate XML, back up.
7. HID gadget change? → runtime only, never at boot, unless isolated with a
   recovery path.

---

Back to [README](../README.md).
