# 02 — Memory tuning and the headless desktop (Xorg, Openbox, VNC, noVNC)

Goal: a usable 1280x720 Linux desktop on **317 MiB of RAM**, accessible in a
browser via noVNC, with a dark modern theme.

Assumes you have flashed OpenStick Debian 13 and are logged in over USB:

```bash
ssh user@192.168.5.1     # password: [YOUR_USER_PASSWORD]
```

---

## 1. Fix the clock first (no RTC battery)

Every cold boot starts with a wrong clock until NTP syncs. Without this, `apt`
fails certificate checks:

```bash
sudo systemctl restart systemd-timesyncd
timedatectl status
```

---

## 2. Memory: zram + swapfile + swappiness

Total swap on this device ends up at **~670 MiB** on top of ~317 MiB RAM.

### 2.1 zram (lz4, 50% = 158.7 MiB)

```bash
sudo apt-get update
sudo apt-get install -y --no-install-recommends zram-tools
```

Configure `/etc/default/zramswap`:

```ini
ALGO=lz4
PERCENT=50
PRIORITY=100
```

```bash
sudo systemctl restart zramswap
zramctl                          # shows /dev/zram0 158.7M, lz4
swapon --show
```

This creates `/dev/zram0` (158.7M compressed swap in RAM; on this stick zram-tools
sizes 50% of RAM and lz4 is the fastest compressor usable on Cortex-A53).

### 2.2 512 MiB swapfile on eMMC

```bash
sudo fallocate -l 512M /swapfile || sudo dd if=/dev/zero of=/swapfile bs=1M count=512 status=progress
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

### 2.3 swappiness

```bash
echo 'vm.swappiness=60' | sudo tee /etc/sysctl.d/99-swappiness.conf
sudo sysctl --system
free -m                          # Swap: ~670 total
```

Why 60: the desktop with a browser/emulator needs anonymous pages moved out
aggressively; zram makes swapping cheap. Total swap is roughly
158.7M (zram) + 512M (swapfile) = **670 MiB**.

---

## 3. Install the desktop stack (lean, `--no-install-recommends`)

```bash
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  xorg openbox lxterminal pcmanfm mousepad htop dbus-x11 \
  tigervnc-standalone-server novnc websockify
```

Follow-ups used by the desktop and the managers/screenshots (installed later as
needed):

```bash
# yad dialogs for Wi-Fi / LTE / GPIO managers; scrot for screenshots
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  yad scrot
# icon theme and dark GTK theme
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  breeze-icon-theme gnome-themes-extra
```

> If the stick's Wi-Fi AP is out of range and there is no internet for `apt`, see
> the USB RNDIS apt-proxy workaround in
> [docs/06-lessons-and-gotchas.md](06-lessons-and-gotchas.md).

---

## 4. TigerVNC on `127.0.0.1:5901` (1280x720x16)

### 4.1 VNC password

VNC only uses the first **8 characters** of a password. `[YOUR_VNC_PASSWORD]` is exactly 8
characters. Create the password file non-interactively:

```bash
mkdir -p /home/user/.config/tigervnc
printf '[YOUR_VNC_PASSWORD]' | vncpasswd -f > /home/user/.config/tigervnc/passwd
chmod 600 /home/user/.config/tigervnc/passwd
```

(`printf` avoids the trailing newline that a here-string/`echo` would add;
the password file is 8 bytes.)

### 4.2 xstartup

`/home/user/.config/tigervnc/xstartup` (starts Openbox with a session D-Bus, with
no desktop-environment session manager):

```sh
#!/bin/sh
unset SESSION_MANAGER
unset DBUS_SESSION_BUS_ADDRESS
exec dbus-launch --exit-with-session openbox-session
```

```bash
chmod +x /home/user/.config/tigervnc/xstartup
```

### 4.3 Service `vncserver-openstick.service`

`/etc/systemd/system/vncserver-openstick.service`:

```ini
[Unit]
Description=TigerVNC OpenStick Desktop (:1, localhost only)
After=network.target

[Service]
Type=forking
User=user
WorkingDirectory=/home/user
ExecStart=/usr/bin/tigervncserver :1 -localhost yes -geometry 1280x720 -depth 16 -rfbport 5901
ExecStop=/usr/bin/tigervncserver -kill :1
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Key points:

- `-localhost yes` → VNC listens only on `127.0.0.1:5901` (never exposed directly).
- `-geometry 1280x720 -depth 16` → low RAM/framebuffer footprint.
- Display is **`:1`** (`DISPLAY=:1`), Xauthority is `/home/user/.Xauthority`.

### 4.4 noVNC + websockify on `0.0.0.0:6080`

`/etc/systemd/system/novnc.service`:

```ini
[Unit]
Description=noVNC Web Desktop (port 6080)
After=vncserver-openstick.service network.target
Requires=vncserver-openstick.service

[Service]
Type=simple
ExecStart=/usr/bin/websockify --web=/usr/share/novnc/ 0.0.0.0:6080 127.0.0.1:5901
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Enable both:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now vncserver-openstick.service novnc.service
systemctl is-active vncserver-openstick novnc     # active active
curl -s -o /dev/null -w "noVNC %{http_code}\n" http://127.0.0.1:6080/vnc.html   # 200
```

Open the desktop in a browser:

- over USB: **http://192.168.5.1:6080/vnc.html**
- over Wi-Fi: **http://[STICK_LAN_IP]:6080/vnc.html** (address from the home router DHCP)

VNC password: **`[YOUR_VNC_PASSWORD]`**.

> LAN only — see the safety warnings in the [README](../README.md).

### 4.5 Portrait-mode toggle (`portrait-mode`)

`scripts/portrait_mode.sh` toggles the desktop between the default landscape
mode (1280x720) and portrait (720x1280) at runtime with `xrandr` on display
`:1`; it does not change the VNC server geometry. `scripts/install_portrait_mode.sh`
installs it as `/usr/local/bin/portrait-mode` (0755) and adds a **Portrait Mode**
desktop launcher (`portrait-mode.desktop` in `~/.local/share/applications` and
`~/Desktop`) plus one **Portrait Mode** item in the Openbox root right-click
menu (`menu.xml`). The installer is idempotent (run as `user`, like
`add_settings_wifi_games.sh`; it uses `sudo` only for `/usr/local/bin`):

```bash
# from the staged scripts/ directory (portrait_mode.sh and portrait-mode.desktop alongside)
bash scripts/install_portrait_mode.sh
```

Usage:

```bash
portrait-mode            # toggle current orientation
portrait-mode status     # print output, orientation and resolution
portrait-mode portrait   # rotate to portrait (720x1280)
portrait-mode landscape  # rotate back to landscape (1280x720)
```

Exit codes: `0` success, `1` failure (no X display, no `xrandr`, or the X server
rejected the change), `2` usage.

How it works:

- Auto-detects the display (`${DISPLAY:-:1}`), `XAUTHORITY` (`$HOME/.Xauthority`
  when present) and the first `connected` output from `xrandr --query` (on this
  stick, `VNC-0`). Orientation is derived from the effective dimensions
  (`720x1280` → portrait, `1280x720` → landscape); the rotation word
  (`normal` / `left` / `right` / `inverted`) is only a label.
- Portrait is applied with `xrandr --output "$OUT" --rotate left` (1280x720 →
  720x1280); landscape with `--rotate normal`. Explicit requests apply whenever
  the rotation differs from the target, so a 1280x720 display rotated
  `inverted`/`right` is normalised, and a 720x1280 mode-set state (shown with
  rotation `normal`) is still portrait. If the X server rejects `--rotate`, it
  falls back to `--mode 1280x720` + the target rotation, then to a mode-set of
  the target size (`720x1280` for portrait, `1280x720` for landscape via
  `--newmode` + `--addmode` + `--mode`, rotation reset to `normal`).
- After every change it re-runs `xrandr --query` and verifies the effective
  state (dimensions, plus rotation for rotate/mode+rotate attempts); success is
  reported only when the re-query matches. Otherwise it exits non-zero — either
  "the X server accepted the request but the state did not change", a "could
  not be re-queried" error if the verification query itself failed, or, if the
  server rejected everything, a message naming a VNC restart with
  `-geometry 720x1280` as the last resort. A per-user `flock` lock
  (`/tmp/portrait-mode-<user>.lock`) serializes concurrent invocations.
- After a verified change it restarts `tint2` only if it is running (waits up
  to ~1s for the old instance to exit and skips the launch if it survives),
  because the panel does not always follow RandR events (best-effort, ignored).

Known limitations:

- Wallpapers are generated at 1280x720 (`scripts/gen_wallpaper.py`) and stay
  landscape; in portrait the background is stretched/mis-cropped rather than
  re-rendered for 720x1280.
- Rotation does not persist across a VNC server restart: the service's
  `-geometry 1280x720` brings the display back at 1280x720.
- Syntax-checked and tested against a mock `xrandr` only — **untested on the
  device** until the stick is back online.

---

## 5. Openbox autostart, right-click menu and LEDs submenu

`/home/user/.config/openbox/autostart` (lean — no `nm-applet`; it cost ~47 MB RSS
and was replaced by the on-demand Wi-Fi Manager):

```sh
pcmanfm --desktop &
tint2 &
```

> Do **not** add `nm-applet` back unless you need it in the tint2 systray; the
> Wi-Fi Manager app covers scanning/joining.

### 5.1 Root right-click menu (`menu.xml`)

The desktop right-click menu (`~/.config/openbox/menu.xml`, final state) contains:

- **Internet** submenu: NetSurf Browser, Dillo Browser (ultra-light), Wi-Fi Manager
  (`nm-connection-editor`)
- LXTerminal
- Files (PCManFM)
- Text Editor (Mousepad)
- AI Chat (aichat) → `lxterminal -e aichat`
- System Monitor (htop) → `lxterminal -e htop`
- Play Doom (`play-doom`)
- Play GTA (demo) (`play-gta`)
- **LEDs** submenu: Auto (normal), Traffic blink, Power light only, All off,
  separator, Test flash (`lxterminal -e sudo led-test`)
- separator
- Reboot (`pkexec reboot`) / Power Off (`pkexec poweroff`)
- LTE / SIM Settings (`lte-manager`)
- **Settings** submenu (pipe menu `~/.config/openbox/pipemenus/settings-menu.sh`)
- Portrait Mode (`portrait-mode`) — toggle landscape 1280x720 / portrait 720x1280

`settings-menu.sh` outputs an `<openbox_pipe_menu>` with: Openbox Configuration
Manager (`obconf`), Customize Look and Feel (`lxappearance`), Display / Screen
Resolution (`lxrandr`), Network Connections (`nm-connection-editor`), Openbox
Autostart (`mousepad`), separator, Restart Openbox (`openbox --reconfigure`),
Reload Desktop (`pcmanfm --desktop`), LTE / SIM Settings, GPIO Manager
(advanced), separator, CPU: Performance (max stock) (`cpu-mode performance`),
CPU: Balanced (schedutil) (`cpu-mode balanced`).

**Inserting a menu into `menu.xml`:** add the `<menu id="..." label="..." execute="..."/>`
line **before the last closing `</menu>`** (do not use `</openbox_menu>`, and do
not insert after the last `</menu>`). `scripts/add_settings_wifi_games.sh` does
this with:

```bash
LAST_CLOSE=$(grep -n '</menu>' "$MENU_XML" | tail -n 1 | cut -d: -f1)
sed -i "${LAST_CLOSE}s|^|  <menu id=\"settings-menu\" label=\"Settings\" execute=\"$SETTINGS_MENU\" />\n|" "$MENU_XML"
```

(It backs up `menu.xml` first and is idempotent.) Validate any pipe menu:

```bash
DISPLAY=:1 ~/.config/openbox/pipemenus/settings-menu.sh | \
  python3 -c 'import sys,xml.etree.ElementTree as E; r=E.parse(sys.stdin).getroot(); print("OK",r.tag)'
openbox --reconfigure
```

### 5.2 LEDs submenu

The **LEDs** submenu calls `/usr/local/bin/led-mode`:
`auto`, `traffic`, `power`, `off`, `test`. LED configuration is documented in
[docs/03-network-apps.md](03-network-apps.md).

![Root menu with LEDs and Settings submenu](images/verify_menu2.png)

---

## 6. Desktop look: PCManFM, tint2, wallpaper, icons, GTK theme, OpenStick-Modern

`scripts/modernize.sh` applies this in one go (it reads files prepared under
`/tmp`: `gpio_manager.py`, `wallpaper_modern.png`; edit the paths at the top of
the script for your own layout). Components:

### 6.1 Desktop background (PCManFM)

`gen_wallpaper.py` (Pillow) generates a 1280x720 dark blue wallpaper with glowing
blobs, dot grid and sine "ribbons", saved as
`/home/user/Pictures/openstick-wallpaper-modern.png`.

`/home/user/.config/pcmanfm/default/desktop-items-0.conf` (final 3×5 grid):

```ini
[*]
wallpaper_mode=stretch
wallpaper_common=1
wallpaper=/home/user/Pictures/openstick-wallpaper-modern.png
desktop_bg=#0a1020
desktop_fg=#e2e8f0
desktop_shadow=#04070f
desktop_font=Sans 10
show_wm_menu=1
sort=mtime;ascending;
show_documents=0
show_trash=0
show_mounts=0
```

Icon positions (x = 24 + 128*col, y = 18 + 96*row):

| Column 1 | Column 2 | Column 3 |
|----------|----------|----------|
| crush.desktop | doom.desktop | wifi-manager.desktop |
| aichat.desktop | gta.desktop | lte-manager.desktop |
| netsurf.desktop | stella.desktop | gpio-manager.desktop |
| dillo.desktop | gnuboy.desktop | ledtest.desktop |
| files.desktop | editor.desktop | terminal.desktop |

The 16 desktop launchers (the 15 below plus `portrait-mode.desktop` from
`install_portrait_mode.sh`) live in `/home/user/.local/share/applications/` and
are copied to `/home/user/Desktop/` and `chmod +x`.

### 6.2 tint2 panel

`/home/user/.config/tint2/tint2rc` (OpenStick modern dark theme):

```ini
panel_items = LTSC
panel_position = bottom center horizontal
panel_size = 100% 40
panel_padding = 6 4 6
panel_background_id = 1
wm_menu = 1
panel_dock = 0
struts = 1
primary_monitor = 1

# Background 1: panel
rounded = 8
border_width = 1
background_color = #0d1628 88
border_color = #38bdf8 40

# Background 2: buttons/tray/clock
rounded = 6
border_width = 1
background_color = #1b2a44 85
border_color = #38bdf8 25

taskbar_mode = single_desktop
taskbar_padding = 2 3 2
taskbar_background_id = 2
taskbar_active_background_id = 2
taskbar_name = 0
only_one_desktop = 1

launcher_alignment = start
launcher_space = 5
launcher_padding = 2 2 2
launcher_icon_size = 26
launcher_item_app = /home/user/.local/share/applications/doom.desktop
launcher_item_app = /home/user/.local/share/applications/gta.desktop
launcher_item_app = /home/user/.local/share/applications/wifi-manager.desktop
launcher_item_app = /home/user/.local/share/applications/lte-manager.desktop
launcher_item_app = /home/user/.local/share/applications/files.desktop
launcher_item_app = /home/user/.local/share/applications/terminal.desktop
launcher_item_app = /home/user/.local/share/applications/aichat.desktop
launcher_item_app = /home/user/.local/share/applications/netsurf.desktop

time1_format = %H:%M   %a %d %b
clock_padding = 8 4
clock_background_id = 2
clock_font_color = #e2e8f0 100
clock_tooltip = OpenStick desktop clock

systray_padding = 3 4 3
systray_background_id = 2
```

(`lt` = launcher + taskbar, `s` = systray, `c` = clock; `panel_items = LTSC` means
launchers, taskbar, systray, clock.)

### 6.3 Icons, GTK theme

`/home/user/.config/gtk-3.0/settings.ini`:

```ini
[Settings]
gtk-theme-name=Adwaita-dark
gtk-icon-theme-name=breeze
gtk-font-name=DejaVu Sans 10
gtk-application-prefer-dark-theme=1
```

`/home/user/.gtkrc-2.0`:

```ini
gtk-theme-name="Adwaita-dark"
gtk-icon-theme-name="breeze"
gtk-font-name="DejaVu Sans 10"
```

```bash
gsettings set org.gnome.desktop.interface gtk-theme 'Adwaita-dark'
gsettings set org.gnome.desktop.interface icon-theme 'breeze'
```

Launcher icons use Breeze icon names (`utilities-terminal`, `applications-internet`,
`applications-network`, `applications-engineering`, `preferences-system`,
`system-file-manager`, `accessories-text-editor`, `applications-games`, `stella`).

**SVG icons need `librsvg2-common`** — without it GTK cannot rasterize SVG icons
and they show as broken/missing. In the browser launchers the icons are also
given as **absolute paths**:

```ini
Icon=/usr/share/icons/breeze/categories/32/applications-internet.svg
```

### 6.4 Openbox theme `OpenStick-Modern`

`/home/user/.config/openbox/themes/OpenStick-Modern/openbox-3/themerc` — a dark
blue flat theme (`#0f172a` client, `#17243a` active title, `#38bdf8` accent
separator, blue `#1d4ed8` menu highlight). Set in `rc.xml`:

```xml
<theme>
  <name>OpenStick-Modern</name>
</theme>
```

`modernize.sh` writes the full `themerc` and rewrites `<theme>...</theme>` in
`rc.xml` via a small Python snippet.

### 6.5 Apply live

```bash
export DISPLAY=:1
export DBUS_SESSION_BUS_ADDRESS="$(tr '\0' '\n' < /proc/$(pgrep -u user -x openbox | head -1)/environ | grep '^DBUS_SESSION_BUS_ADDRESS=' | cut -d= -f2-)"
pkill -x tint2; pkill -x pcmanfm; sleep 1
nohup tint2 >/tmp/tint2.log 2>&1 &
nohup pcmanfm --desktop >/tmp/pcmanfm.log 2>&1 &
openbox --reconfigure
```

> `sudo` drops `XAUTHORITY` (and `DISPLAY`) — when running X apps from SSH use
> `DISPLAY=:1 XAUTHORITY=/home/user/.Xauthority`, or run yad/X apps as `user`,
> never as `sudo`. See [docs/06-lessons-and-gotchas.md](06-lessons-and-gotchas.md).

---

## 7. Result

| Modern dark theme | Breeze icons + Adwaita-dark |
|---|---|
| ![dark theme applied](images/modern_desktop.png) | ![icons and GTK](images/modern_desktop2.png) |

| Browsers added | Lean desktop |
|---|---|
| ![browsers added](images/modern_desktop3.png) | ![lean desktop](images/final_lean.png) |

| Full desktop | After reboot |
|---|---|
| ![final desktop](images/final_desktop.png) | ![after reboot](images/final_after_reboot.png) |

Next: [docs/03-network-apps.md](03-network-apps.md).
