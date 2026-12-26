#!/usr/bin/env bash
set -euo pipefail

echo "[1/6] GPIO Manager app..."
# Fail fast with a clear message if the staged inputs are missing
# (set -e would otherwise abort deep inside install/cp with a bare error).
for f in /tmp/gpio_manager.py /tmp/wallpaper_modern.png; do
  if [ ! -f "$f" ]; then
    echo "ERROR: $f not found - stage it in /tmp first (see scripts/README.md)." >&2
    exit 1
  fi
done
sudo install -m 0644 /tmp/gpio_manager.py /usr/local/lib/gpio_manager.py
sudo tee /usr/local/bin/gpio-manager >/dev/null <<'EOF'
#!/usr/bin/env bash
exec sudo python3 /usr/local/lib/gpio_manager.py "$@"
EOF
sudo chmod +x /usr/local/bin/gpio-manager
echo 'SUBSYSTEM=="gpio", KERNEL=="gpiochip*", GROUP="gpio", MODE="0660"' | sudo tee /etc/udev/rules.d/99-gpio-user.rules >/dev/null
sudo getent group gpio >/dev/null || sudo groupadd gpio
sudo usermod -aG gpio user 2>/dev/null || true
sudo udevadm control --reload-rules 2>/dev/null || true

mkdir -p /home/user/.local/share/applications /home/user/Desktop /home/user/Pictures
cat > /home/user/.local/share/applications/gpio-manager.desktop <<'EOF'
[Desktop Entry]
Type=Application
Name=GPIO Manager
Comment=Inspect and control OpenStick GPIO lines (advanced)
Exec=gpio-manager
Icon=applications-engineering
Terminal=false
Categories=Settings;System;
EOF
cp -f /home/user/.local/share/applications/gpio-manager.desktop /home/user/Desktop/gpio-manager.desktop
chmod +x /home/user/Desktop/gpio-manager.desktop

if [ -f /home/user/.config/openbox/pipemenus/settings-menu.sh ] && ! grep -q 'gpio-manager' /home/user/.config/openbox/pipemenus/settings-menu.sh; then
  sed -i 's|</openbox_pipe_menu>|  <item label="GPIO Manager (advanced)">\n    <action name="Execute">\n      <command>gpio-manager</command>\n    </action>\n  </item>\n</openbox_pipe_menu>|' /home/user/.config/openbox/pipemenus/settings-menu.sh
fi

echo "[2/6] Modern wallpaper..."
cp -f /tmp/wallpaper_modern.png /home/user/Pictures/openstick-wallpaper-modern.png
chown user:user /home/user/Pictures/openstick-wallpaper-modern.png

echo "[3/6] Dark GTK theme + Breeze icons..."
mkdir -p /home/user/.config/gtk-3.0
cat > /home/user/.config/gtk-3.0/settings.ini <<'EOF'
[Settings]
gtk-theme-name=Adwaita-dark
gtk-icon-theme-name=breeze
gtk-font-name=DejaVu Sans 10
gtk-application-prefer-dark-theme=1
EOF
cat > /home/user/.gtkrc-2.0 <<'EOF'
gtk-theme-name="Adwaita-dark"
gtk-icon-theme-name="breeze"
gtk-font-name="DejaVu Sans 10"
EOF
gsettings set org.gnome.desktop.interface gtk-theme 'Adwaita-dark' 2>/dev/null || true
gsettings set org.gnome.desktop.interface icon-theme 'breeze' 2>/dev/null || true

echo "[4/6] Modern dark Openbox window theme..."
mkdir -p /home/user/.config/openbox/themes/OpenStick-Modern/openbox-3
cat > /home/user/.config/openbox/themes/OpenStick-Modern/openbox-3/themerc <<'EOF'
border.width: 1
padding.width: 4
padding.height: 3
window.client.padding.width: 2
window.label.text.justify: center
window.active.border.color: #1e3a5f
window.inactive.border.color: #223047
window.*.client.color: #0f172a
window.*.title.bg: flat
window.active.title.bg.color: #17243a
window.inactive.title.bg.color: #111c2e
window.active.label.bg: parentrelative
window.inactive.label.bg: parentrelative
window.active.button.*.bg: parentrelative
window.active.button.*.image.color: #cbd5e1
window.active.button.*.pressed.image.color: #38bdf8
window.active.button.*.hover.image.color: #ffffff
window.inactive.button.*.bg: parentrelative
window.inactive.button.*.image.color: #64748b
window.inactive.button.*.hover.image.color: #cbd5e1
window.active.label.text.color: #e2e8f0
window.inactive.label.text.color: #94a3b8
window.active.title.separator.color: #38bdf8
window.inactive.title.separator.color: #1e293b
menu.border.width: 1
menu.separator.width: 1
menu.separator.color: #1e3a5f
menu.items.bg: flat
menu.items.bg.color: #111c2e
menu.items.text.color: #e2e8f0
menu.items.disabled.text.color: #64748b
menu.items.active.bg: flat
menu.items.active.bg.color: #1d4ed8
menu.items.active.text.color: #ffffff
menu.title.bg: flat
menu.title.bg.color: #17243a
menu.title.text.color: #e2e8f0
EOF
python3 - <<'PY'
p='/home/user/.config/openbox/rc.xml'
s=open(p).read()
import re
if '<theme>' in s:
    s=re.sub(r'<theme>.*?</theme>', '<theme>\n    <name>OpenStick-Modern</name>\n  </theme>', s, flags=re.S)
else:
    s=s.replace('</openbox_config>', '  <theme>\n    <name>OpenStick-Modern</name>\n  </theme>\n</openbox_config>')
open(p,'w').write(s)
PY

echo "[5/6] Modern panel + tidy desktop icons..."
cat > /home/user/.config/tint2/tint2rc <<'EOF'
# Tint2 panel - OpenStick modern dark theme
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

time1_format = %H:%M   %a %d %b
clock_padding = 8 4
clock_background_id = 2
clock_font_color = #e2e8f0 100
clock_tooltip = OpenStick desktop clock

systray_padding = 3 4 3
systray_background_id = 2
EOF

# Assign better icons to launchers
set_icon() { sed -i "s|^Icon=.*|Icon=$2|" "/home/user/.local/share/applications/$1" "/home/user/Desktop/$1" 2>/dev/null || true; }
set_icon crush.desktop utilities-terminal
set_icon aichat.desktop utilities-terminal
set_icon terminal.desktop utilities-terminal
set_icon editor.desktop accessories-text-editor
set_icon files.desktop system-file-manager
set_icon wifi-manager.desktop applications-internet
set_icon lte-manager.desktop applications-network
set_icon gpio-manager.desktop applications-engineering
set_icon ledtest.desktop preferences-system
set_icon stella.desktop stella
set_icon gnuboy.desktop applications-games

# Tidy aligned desktop grid (2 columns)
cat > /home/user/.config/pcmanfm/default/desktop-items-0.conf <<'EOF'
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
show_trash=1
show_mounts=1

[crush.desktop]
x=24
y=18
[aichat.desktop]
x=148
y=18
[doom.desktop]
x=24
y=118
[gta.desktop]
x=148
y=118
[wifi-manager.desktop]
x=24
y=218
[lte-manager.desktop]
x=148
y=218
[gpio-manager.desktop]
x=24
y=318
[files.desktop]
x=148
y=318
[editor.desktop]
x=24
y=418
[ledtest.desktop]
x=148
y=418
[stella.desktop]
x=24
y=518
[gnuboy.desktop]
x=148
y=518
[terminal.desktop]
x=24
y=618
EOF

echo "[6/6] Applying live..."
export DISPLAY=:1
# Resolve the session bus from the running openbox process instead of a
# hardcoded PID (the PID changes every reboot).
SESSION_PID="$(pgrep -u user -x openbox | head -n 1 || true)"
if [ -n "$SESSION_PID" ] && [ -r "/proc/$SESSION_PID/environ" ]; then
  export DBUS_SESSION_BUS_ADDRESS="$(tr '\0' '\n' < "/proc/$SESSION_PID/environ" | grep '^DBUS_SESSION_BUS_ADDRESS=' | cut -d= -f2-)"
else
  echo "      WARNING: could not resolve DBUS_SESSION_BUS_ADDRESS; live reconfigure may be skipped." >&2
fi
pkill -x tint2 2>/dev/null || true
pkill -x pcmanfm 2>/dev/null || true
sleep 1
nohup tint2 >/tmp/tint2.log 2>&1 &
sleep 1
nohup pcmanfm --desktop >/tmp/pcmanfm.log 2>&1 &
sleep 2
openbox --reconfigure
echo "DONE_MODERN"
