#!/usr/bin/env bash
# OpenStick (Qualcomm MSM8916, Debian 13 trixie, Openbox + PCManFM + tint2)
# Adds, idempotently where reasonable:
#   1) A "Settings" entry in the Openbox desktop right-click menu (pipe menu)
#   2) Wi-Fi management (nm-applet in autostart + Wi-Fi Manager launcher)
#   3) Lightweight Atari 2600 / Game Boy emulators with desktop launchers
set -euo pipefail

# If invoked as root (e.g. over ssh), re-run as "user" so files we create in
# /home/user keep the right owner; apt calls below still go through sudo.
if [ "$(id -u)" -eq 0 ] && id user >/dev/null 2>&1; then
  exec sudo -u user -H bash "$(cd "$(dirname "$0")" && pwd)/$(basename "$0")" "$@"
fi

USER_HOME="/home/user"
APPS_DIR="$USER_HOME/.local/share/applications"
DESKTOP_DIR="$USER_HOME/Desktop"
OPENBOX_DIR="$USER_HOME/.config/openbox"
MENU_XML="$OPENBOX_DIR/menu.xml"
AUTOSTART="$OPENBOX_DIR/autostart"
PIPEMENUS_DIR="$OPENBOX_DIR/pipemenus"
SETTINGS_MENU="$PIPEMENUS_DIR/settings-menu.sh"
ROMS_DIR="$USER_HOME/ROMs"

apt_install() {
  sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends "$@"
}

mkdir -p "$APPS_DIR" "$DESKTOP_DIR" "$PIPEMENUS_DIR" "$ROMS_DIR"

# ---------------------------------------------------------------------------
# 1) SETTINGS MENU
# ---------------------------------------------------------------------------
echo "[1/4] Settings menu: installing obconf, lxappearance, lxrandr..."
apt_install obconf lxappearance lxrandr

echo "      Writing $SETTINGS_MENU ..."
cat > "$SETTINGS_MENU" <<'EOF'
#!/usr/bin/env bash
# Openbox pipe menu: Settings
cat <<'XML'
<openbox_pipe_menu>
  <item label="Openbox Configuration Manager">
    <action name="Execute">
      <command>obconf</command>
    </action>
  </item>
  <item label="Customize Look and Feel">
    <action name="Execute">
      <command>lxappearance</command>
    </action>
  </item>
  <item label="Display / Screen Resolution">
    <action name="Execute">
      <command>lxrandr</command>
    </action>
  </item>
  <item label="Network Connections">
    <action name="Execute">
      <command>nm-connection-editor</command>
    </action>
  </item>
  <item label="Openbox Autostart">
    <action name="Execute">
      <command>lxterminal -e "mousepad /home/user/.config/openbox/autostart"</command>
    </action>
  </item>
  <separator />
  <item label="Restart Openbox">
    <action name="Execute">
      <command>openbox --reconfigure</command>
    </action>
  </item>
  <item label="Reload Desktop">
    <action name="Execute">
      <command>pcmanfm --desktop</command>
    </action>
  </item>
</openbox_pipe_menu>
XML
EOF
chmod +x "$SETTINGS_MENU"

if [ -f "$MENU_XML" ]; then
  if grep -q 'settings-menu\.sh' "$MENU_XML"; then
    echo "      menu.xml already references settings-menu.sh; leaving it unchanged."
  else
    BACKUP="$MENU_XML.bak.$(date +%Y%m%d-%H%M%S)"
    cp -a "$MENU_XML" "$BACKUP"
    echo "      Backed up menu.xml to $BACKUP"
    LAST_CLOSE=$(grep -n '</menu>' "$MENU_XML" | tail -n 1 | cut -d: -f1 || true)
    if [ -n "$LAST_CLOSE" ]; then
      sed -i "${LAST_CLOSE}s|^|  <menu id=\"settings-menu\" label=\"Settings\" execute=\"$SETTINGS_MENU\" />\n|" "$MENU_XML"
      echo "      Inserted Settings submenu into menu.xml before the closing </menu>."
    else
      echo "      WARNING: no </menu> tag found in menu.xml; not modified."
    fi
  fi
else
  echo "      NOTE: $MENU_XML does not exist; skipping menu insertion."
fi

# ---------------------------------------------------------------------------
# 2) WIFI MANAGEMENT APP
# ---------------------------------------------------------------------------
echo "[2/4] Wi-Fi management: installing network-manager-gnome (nm-applet, nm-connection-editor)..."
apt_install network-manager-gnome

if [ ! -f "$AUTOSTART" ]; then
  : > "$AUTOSTART"
fi
if grep -q 'nm-applet' "$AUTOSTART"; then
  echo "      autostart already contains nm-applet; leaving it unchanged."
else
  # Make sure we start on a fresh line if the file lacks a trailing newline.
  if [ -s "$AUTOSTART" ] && [ "$(tail -c 1 "$AUTOSTART" | wc -l)" -eq 0 ]; then
    printf '\n' >> "$AUTOSTART"
  fi
  printf 'nm-applet --indicator &\n' >> "$AUTOSTART"
  echo "      Added 'nm-applet --indicator &' to $AUTOSTART"
fi

cat > "$APPS_DIR/wifi-manager.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Wi-Fi Manager
Comment=Manage Wi-Fi and network connections
Exec=nm-connection-editor
Icon=nm-device-wifi
Terminal=false
Categories=Settings;Network;
EOF
echo "      Created $APPS_DIR/wifi-manager.desktop"

echo "      NOTE: tint2 needs 'systray = 1' in its tint2rc for the nm-applet icon"
echo "            to appear in the panel. tint2rc was NOT modified by this script."

# ---------------------------------------------------------------------------
# 3) OLD CONSOLE GAME EMULATORS
# ---------------------------------------------------------------------------
echo "[3/4] Emulators: installing stella, gnuboy-sdl, python3-tk, xdg-utils..."
# "gnuboy" is only a source package; the installable SDL binary package in
# Debian trixie is gnuboy-sdl (contrib component must be enabled).
EMU_PKGS=(stella python3-tk xdg-utils)
if apt-cache show gnuboy-sdl >/dev/null 2>&1; then
  EMU_PKGS+=(gnuboy-sdl)
else
  echo "      WARNING: gnuboy-sdl not found in apt lists (contrib not enabled?); skipping gnuboy."
fi
apt_install "${EMU_PKGS[@]}"

mkdir -p "$ROMS_DIR/atari2600" "$ROMS_DIR/gameboy"

cat > "$APPS_DIR/stella.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Stella (Atari 2600)
Comment=Atari 2600 emulator
Exec=stella %F
Icon=stella
Terminal=false
Categories=Game;Emulator;
EOF

# Package gnuboy-sdl installs the binary as /usr/games/sdlgnuboy and ships no
# icon, so use the absolute path and a generic games icon.
cat > "$APPS_DIR/gnuboy.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=Gnuboy (Game Boy)
Comment=Game Boy / Game Boy Color emulator
Exec=/usr/games/sdlgnuboy %F
Icon=applications-games
Terminal=false
Categories=Game;Emulator;
EOF

for f in wifi-manager.desktop stella.desktop gnuboy.desktop; do
  cp -f "$APPS_DIR/$f" "$DESKTOP_DIR/$f"
  chmod +x "$DESKTOP_DIR/$f"
done
echo "      Launchers copied to $DESKTOP_DIR/ and marked executable."
echo "      ROM folders ready: $ROMS_DIR/atari2600 and $ROMS_DIR/gameboy"

# ---------------------------------------------------------------------------
# 4) REFRESH
# ---------------------------------------------------------------------------
echo "[4/4] Refreshing desktop menu database and Openbox..."
xdg-desktop-menu forceupdate || echo "      WARNING: xdg-desktop-menu forceupdate failed (ignored)."
openbox --reconfigure || echo "      WARNING: openbox --reconfigure failed (ignored; run it from the desktop session if needed)."

echo "DONE."
echo "  - Copy Atari 2600 ROMs (.bin/.a26) into $ROMS_DIR/atari2600/"
echo "  - Copy Game Boy ROMs (.gb/.gbc) into $ROMS_DIR/gameboy/"
echo "  - Launch the emulators from the Desktop icons (or right-click > Settings)."
echo "  - Open the device's VNC URL in a browser to verify the Settings menu,"
echo "    the Wi-Fi Manager launcher and the emulator launchers."
echo "  - For the nm-applet icon in the tint2 panel: add 'systray = 1' to tint2rc, restart tint2."
