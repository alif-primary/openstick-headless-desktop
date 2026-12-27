#!/usr/bin/env bash
# OpenStick (Qualcomm MSM8916, Debian 13 trixie, Openbox + PCManFM + tint2)
# Installs the Portrait Mode toggle, idempotently:
#   1) /usr/local/bin/portrait-mode (from scripts/portrait_mode.sh, 0755)
#   2) portrait-mode.desktop in ~/.local/share/applications and ~/Desktop
#   3) One "Portrait Mode" item in the Openbox root right-click menu (menu.xml)
set -euo pipefail

# If invoked as root (e.g. over ssh), re-run as "user" so files we create in
# /home/user keep the right owner; the /usr/local install still goes through sudo.
if [ "$(id -u)" -eq 0 ] && id user >/dev/null 2>&1; then
  exec sudo -u user -H bash "$(cd "$(dirname "$0")" && pwd)/$(basename "$0")" "$@"
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
USER_HOME="/home/user"
APPS_DIR="$USER_HOME/.local/share/applications"
DESKTOP_DIR="$USER_HOME/Desktop"
OPENBOX_DIR="$USER_HOME/.config/openbox"
MENU_XML="$OPENBOX_DIR/menu.xml"
BIN_PATH="/usr/local/bin/portrait-mode"
SRC_SCRIPT="$SCRIPT_DIR/portrait_mode.sh"
SRC_DESKTOP="$SCRIPT_DIR/portrait-mode.desktop"

for f in "$SRC_SCRIPT" "$SRC_DESKTOP"; do
  if [ ! -f "$f" ]; then
    echo "ERROR: $f not found - copy portrait_mode.sh and portrait-mode.desktop next to this installer." >&2
    exit 1
  fi
done

CHANGES=()
changed() {
  CHANGES+=("$1")
  echo "      $1"
}

mkdir -p "$APPS_DIR" "$DESKTOP_DIR"

# ---------------------------------------------------------------------------
# 1) BINARY
# ---------------------------------------------------------------------------
echo "[1/3] Installing $BIN_PATH ..."
if [ -f "$BIN_PATH" ] && cmp -s "$SRC_SCRIPT" "$BIN_PATH"; then
  echo "      $BIN_PATH is already up to date; skipped."
else
  sudo install -m 0755 "$SRC_SCRIPT" "$BIN_PATH"
  changed "Installed $BIN_PATH (0755) from portrait_mode.sh."
fi

# ---------------------------------------------------------------------------
# 2) DESKTOP LAUNCHER
# ---------------------------------------------------------------------------
echo "[2/3] Installing Portrait Mode launcher ..."
APPS_DESKTOP="$APPS_DIR/portrait-mode.desktop"
if [ -f "$APPS_DESKTOP" ] && cmp -s "$SRC_DESKTOP" "$APPS_DESKTOP"; then
  if [ "$(stat -c %a "$APPS_DESKTOP" 2>/dev/null || echo '')" != "644" ]; then
    chmod 0644 "$APPS_DESKTOP"
    changed "Fixed mode on $APPS_DESKTOP (0644)."
  else
    echo "      $APPS_DESKTOP is already up to date; skipped."
  fi
else
  install -m 0644 "$SRC_DESKTOP" "$APPS_DESKTOP"
  changed "Installed $APPS_DESKTOP."
fi
DESKTOP_LAUNCHER="$DESKTOP_DIR/portrait-mode.desktop"
if [ -f "$DESKTOP_LAUNCHER" ] && cmp -s "$SRC_DESKTOP" "$DESKTOP_LAUNCHER" && [ -x "$DESKTOP_LAUNCHER" ]; then
  echo "      $DESKTOP_LAUNCHER is already up to date; skipped."
else
  install -m 0755 "$SRC_DESKTOP" "$DESKTOP_LAUNCHER"
  changed "Copied launcher to $DESKTOP_LAUNCHER."
fi

# ---------------------------------------------------------------------------
# 3) OPENBOX ROOT MENU
# ---------------------------------------------------------------------------
echo "[3/3] Adding Portrait Mode item to $MENU_XML ..."
MENU_INSERTED=0
if [ -f "$MENU_XML" ]; then
  if grep -Eq '<command>(/usr/local/bin/)?portrait-mode</command>' "$MENU_XML"; then
    echo "      menu.xml already has the Portrait Mode item; leaving it unchanged."
  else
    LAST_CLOSE=$(grep -n '</menu>' "$MENU_XML" | tail -n 1 | cut -d: -f1 || true)
    # Only insert when the last </menu> is alone on its line (the root menu's
    # closing tag); otherwise a line-based insertion could land inside the
    # wrong menu or outside the root menu.
    if [ -n "$LAST_CLOSE" ] \
       && sed -n "${LAST_CLOSE}p" "$MENU_XML" | grep -Eq '^[[:space:]]*</menu>[[:space:]]*$'; then
      BACKUP="$MENU_XML.bak.$(date +%Y%m%d-%H%M%S)-$$"
      cp -a "$MENU_XML" "$BACKUP"
      echo "      Backed up menu.xml to $BACKUP"
      sed -i "${LAST_CLOSE}s|^|  <item label=\"Portrait Mode\">\n    <action name=\"Execute\">\n      <command>portrait-mode</command>\n    </action>\n  </item>\n|" "$MENU_XML"
      MENU_INSERTED=1
      changed "Inserted Portrait Mode item into menu.xml."
    else
      echo "      WARNING: the last </menu> in $MENU_XML is not alone on its line; not modified." >&2
      echo "      Add the Portrait Mode item manually (execute 'portrait-mode')." >&2
    fi
  fi
else
  echo "      NOTE: $MENU_XML does not exist; skipping menu insertion."
fi

# ---------------------------------------------------------------------------
# REFRESH + SUMMARY
# ---------------------------------------------------------------------------
# Same display detection as portrait_mode.sh (VNC serves :1; ssh may lack DISPLAY).
DISPLAY_VAL="${DISPLAY:-:1}"
XAUTH="${XAUTHORITY:-}"
if [ -z "$XAUTH" ] && [ -n "${HOME:-}" ] && [ -f "$HOME/.Xauthority" ]; then
  XAUTH="$HOME/.Xauthority"
fi
export DISPLAY="$DISPLAY_VAL"
if [ -n "$XAUTH" ]; then
  export XAUTHORITY="$XAUTH"
fi

xdg-desktop-menu forceupdate >/dev/null 2>&1 || echo "      WARNING: xdg-desktop-menu forceupdate failed (ignored)."
RECONFIGURED=0
if openbox --reconfigure >/dev/null 2>&1; then
  RECONFIGURED=1
else
  echo "      NOTE: could not reach Openbox on DISPLAY=$DISPLAY; menu change needs a reload."
fi

echo
echo "Summary:"
if [ "${#CHANGES[@]}" -eq 0 ]; then
  echo "  - nothing changed (already installed)."
else
  for c in "${CHANGES[@]}"; do
    echo "  - $c"
  done
fi
if [ "$RECONFIGURED" = "0" ] && [ "$MENU_INSERTED" = "1" ]; then
  echo "  - menu item installed; run openbox --reconfigure (or relogin) to see it."
fi
echo "Try it from the desktop: right-click the root window > Portrait Mode, or run 'portrait-mode status'."
