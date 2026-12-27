#!/usr/bin/env bash
# portrait-mode: toggle/switch the OpenStick desktop between landscape (1280x720)
# and portrait (720x1280) on the TigerVNC X display (:1, 1280x720 default).
#
# Usage:
#   portrait-mode            toggle current orientation
#   portrait-mode status     print current orientation and resolution
#   portrait-mode portrait   switch to portrait (720x1280)
#   portrait-mode landscape  switch to landscape (1280x720)
#   portrait-mode -h|--help  show this help
#
# Exit codes: 0 success, 1 failure, 2 usage
set -u

PROG="$(basename "$0")"

# Auto-detect the X display and authority file (VNC serves :1; ssh sessions
# often lack DISPLAY, and sudo drops XAUTHORITY).
DISPLAY_VAL="${DISPLAY:-:1}"
XAUTH="${XAUTHORITY:-}"
if [ -z "$XAUTH" ] && [ -n "${HOME:-}" ] && [ -f "$HOME/.Xauthority" ]; then
  XAUTH="$HOME/.Xauthority"
fi
export DISPLAY="$DISPLAY_VAL"
if [ -n "$XAUTH" ]; then
  export XAUTHORITY="$XAUTH"
fi

usage() {
  cat <<EOF
Usage: $PROG [status|portrait|landscape|-h|--help]

  (no argument)  toggle the current orientation
  status         print the current orientation and resolution
  portrait       switch to portrait (720x1280)
  landscape      switch to landscape (1280x720)
  -h, --help     show this help

Exit codes: 0 success, 1 failure, 2 usage
EOF
}

die() {
  echo "$PROG: $*" >&2
  exit 1
}

# Parse `xrandr --query` and print "<output> <WxH> <rotation>" for the first
# connected output. xrandr only prints a rotation token when the output is
# rotated (normal is implicit), so default to "normal" when it is absent.
parse_connected() {
  printf '%s\n' "$1" | awk '
    / connected/ {
      name = $1; res = ""; rot = ""
      for (i = 2; i <= NF; i++) {
        if ($i ~ /^[0-9]+x[0-9]+[+-][0-9]+[+-][0-9]+$/) {
          res = $i
          sub(/[+-].*$/, "", res)
          if (i + 1 <= NF && $(i + 1) ~ /^(normal|left|right|inverted)$/) rot = $(i + 1)
          break
        }
      }
      if (res == "") next
      if (rot == "") rot = "normal"
      print name, res, rot
      exit
    }'
}

# Derive the orientation from the effective (post-rotation) dimensions parsed
# from the geometry: 720x1280 is portrait regardless of the rotation word (the
# mode-set fallback reports 720x1280 with rotation "normal") and 1280x720 is
# landscape regardless of the rotation word ("inverted" is landscape upside
# down, "left"/"right" swap the dimensions so they already read 720x1280).
orient_from_dims() {
  w="${1%x*}"
  h="${1#*x}"
  case "$w" in ''|*[!0-9]*) return 1 ;; esac
  case "$h" in ''|*[!0-9]*) return 1 ;; esac
  if [ "$h" -gt "$w" ]; then
    echo portrait
  elif [ "$w" -gt "$h" ]; then
    echo landscape
  else
    return 1
  fi
}

# Query xrandr and populate OUT, RES, ROT, ORIENT (and STATE_MSG on failure).
read_state() {
  query_out=""
  if ! query_out="$(xrandr --query 2>&1)"; then
    STATE_MSG="cannot query X display $DISPLAY (is the VNC server running and XAUTHORITY correct?): $query_out"
    return 1
  fi
  query_parsed="$(parse_connected "$query_out")"
  if [ -z "$query_parsed" ]; then
    STATE_MSG="no connected output reported by 'xrandr --query' on $DISPLAY"
    return 1
  fi
  OUT="$(printf '%s\n' "$query_parsed" | awk '{print $1}')"
  RES="$(printf '%s\n' "$query_parsed" | awk '{print $2}')"
  ROT="$(printf '%s\n' "$query_parsed" | awk '{print $3}')"
  ORIENT="$(orient_from_dims "$RES" 2>/dev/null || true)"
  if [ -z "$ORIENT" ]; then
    # Square/unknown geometry: fall back to the rotation word.
    case "$ROT" in
      normal) ORIENT="landscape" ;;
      *)      ORIENT="portrait" ;;
    esac
  fi
  STATE_MSG=""
  return 0
}

# tint2 does not always follow RandR events, so restart it after a change.
# Best-effort only: a missing panel or permission problem must never turn a
# successful rotation into a failure.
nudge_desktop() {
  user="$(id -un 2>/dev/null || true)"
  if [ -z "$user" ] \
     || ! command -v tint2 >/dev/null 2>&1 \
     || ! command -v pgrep >/dev/null 2>&1 \
     || ! command -v pkill >/dev/null 2>&1; then
    return 0
  fi
  if ! pgrep -x -u "$user" tint2 >/dev/null 2>&1; then
    return 0
  fi
  pkill -x -u "$user" tint2 >/dev/null 2>&1 || true
  # Give the old panel up to ~1s to exit before starting the new instance.
  i=0
  while pgrep -x -u "$user" tint2 >/dev/null 2>&1 && [ "$i" -lt 10 ]; do
    sleep 0.1 2>/dev/null || sleep 1
    i=$((i + 1))
  done
  # If the old instance survived the wait, skip the launch rather than run a
  # duplicate panel (best-effort either way).
  if pgrep -x -u "$user" tint2 >/dev/null 2>&1; then
    return 0
  fi
  # Close the flock fd (9) in the child so the new tint2 does not hold the lock.
  nohup tint2 </dev/null >/dev/null 2>&1 9>&- &
  return 0
}

# Re-query and check the effective state against the target. A rotate or
# mode-plus-rotate attempt must match both dimensions and rotation; the pure
# mode-set fallback (for X servers that reject rotation) cannot rotate, so for
# portrait it accepts rotation "normal" as long as the dimensions are 720x1280.
verify_state() {
  want="$1"
  strict="$2"
  read_state || return 1
  if [ "$want" = "portrait" ]; then
    target_res="720x1280"
    target_rot="left"
  else
    target_res="1280x720"
    target_rot="normal"
  fi
  if [ "$RES" != "$target_res" ]; then
    return 1
  fi
  if [ "$ROT" = "$target_rot" ]; then
    return 0
  fi
  if [ "$strict" = "no" ] && [ "$want" = "portrait" ] && [ "$ROT" = "normal" ]; then
    return 0
  fi
  return 1
}

# Define/add a mode of the target size for the rotation-rejecting fallback.
# The timing values are nominal 60 Hz CVT-style approximations; Xvnc ignores
# the clock and uses only the mode name/dimensions.
add_target_mode() {
  mode="$1"
  clock=74.50
  case "$mode" in
    720x1280)
      hdisp=720; hsyncstart=784; hsyncend=856; htotal=976
      vdisp=1280; vsyncstart=1283; vsyncend=1288; vtotal=1316
      ;;
    1280x720)
      hdisp=1280; hsyncstart=1344; hsyncend=1472; htotal=1664
      vdisp=720; vsyncstart=723; vsyncend=728; vtotal=748
      ;;
    *) return 1 ;;
  esac
  # --newmode / --addmode may report "already exists" on repeat runs; only the
  # following --mode switch decides whether the fallback worked.
  xrandr --newmode "$mode" "$clock" \
    "$hdisp" "$hsyncstart" "$hsyncend" "$htotal" \
    "$vdisp" "$vsyncstart" "$vsyncend" "$vtotal" -hsync +vsync >/dev/null 2>&1 || true
  xrandr --addmode "$OUT" "$mode" >/dev/null 2>&1 || true
  return 0
}

apply_orientation() {
  want="$1"
  if [ "$want" = "portrait" ]; then
    target_res="720x1280"
    target_rot="left"
  else
    target_res="1280x720"
    target_rot="normal"
  fi

  # Already in the exact target state (dimensions + rotation)?
  if [ "$RES" = "$target_res" ] && [ "$ROT" = "$target_rot" ]; then
    echo "Already in $want mode: $OUT $ROT $RES (nothing to do)."
    return 0
  fi

  accepted=0
  last_err=""

  # 1) Preferred: rotate in place. xrandr swaps width/height for left/right,
  #    so rotating 1280x720 left gives 720x1280 and --rotate normal gives
  #    1280x720 back. Runs even when the dimensions already match but the
  #    rotation differs (e.g. 1280x720 "inverted", or a 720x1280 mode with
  #    rotation "right").
  if [ "$ROT" != "$target_rot" ]; then
    if err="$(xrandr --output "$OUT" --rotate "$target_rot" 2>&1)"; then
      accepted=1
      if verify_state "$want" yes; then
        echo "Switched $OUT to $want mode ($target_rot, $target_res)."
        nudge_desktop
        return 0
      fi
      echo "$PROG: xrandr --rotate $target_rot was accepted but left $OUT at $RES ($ROT); trying fallback..." >&2
    else
      last_err="$err"
      echo "$PROG: xrandr --output $OUT --rotate $target_rot failed; trying fallback..." >&2
      if [ -n "$err" ]; then
        echo "$PROG:   xrandr said: $err" >&2
      fi
    fi
  fi

  # 2) Switch to the 1280x720 mode together with the target rotation. Needed
  #    when the current mode is already rotated the other way (e.g. the
  #    720x1280 mode-set fallback state) or when --rotate alone was rejected.
  if err="$(xrandr --output "$OUT" --mode 1280x720 --rotate "$target_rot" 2>&1)"; then
    accepted=1
    if verify_state "$want" yes; then
      echo "Switched $OUT to $want mode via mode-set (1280x720 + $target_rot)."
      nudge_desktop
      return 0
    fi
  else
    last_err="$err"
  fi

  # 3) Last resort for X servers that reject rotation: add/switch to a mode of
  #    the target size and reset rotation to normal, so a previous --rotate
  #    left does not leave the display portrait-shaped for a landscape request.
  add_target_mode "$target_res"
  if err="$(xrandr --output "$OUT" --mode "$target_res" --rotate normal 2>&1)"; then
    accepted=1
    if verify_state "$want" no; then
      echo "Switched $OUT to $want mode via mode-set ($target_res, rotation normal)."
      nudge_desktop
      return 0
    fi
  else
    last_err="$err"
  fi
  # Some X servers reject even "--rotate normal"; retry with the mode switch alone.
  if err="$(xrandr --output "$OUT" --mode "$target_res" 2>&1)"; then
    accepted=1
    if verify_state "$want" no; then
      echo "Switched $OUT to $want mode via mode-set ($target_res)."
      nudge_desktop
      return 0
    fi
  else
    last_err="$err"
  fi

  # Never report success unless the re-query confirmed the target state.
  requery_failed=0
  if ! read_state >/dev/null 2>&1; then
    requery_failed=1
  fi
  if [ "$requery_failed" = "1" ]; then
    if [ "$accepted" = "1" ]; then
      echo "$PROG: ERROR: the X server accepted the request but the display could not be re-queried to verify the result" >&2
    else
      echo "$PROG: ERROR: could not switch $OUT to $want mode, and the display could not be re-queried" >&2
    fi
    if [ -n "$STATE_MSG" ]; then
      echo "$PROG:   $STATE_MSG" >&2
    fi
  elif [ "$accepted" = "1" ]; then
    echo "$PROG: ERROR: the X server accepted the request but the state did not change" >&2
    echo "$PROG:   (wanted $want: $target_res $target_rot; still $RES $ROT on $OUT)." >&2
  else
    echo "$PROG: ERROR: could not switch $OUT to $want mode." >&2
    if [ -n "$last_err" ]; then
      echo "$PROG:   last xrandr error: $last_err" >&2
    fi
    echo "$PROG:   The X server rejected --rotate $target_rot and the mode-set" >&2
    echo "$PROG:   fallbacks (--mode 1280x720 + $target_rot, --mode $target_res)." >&2
  fi
  echo "$PROG:   Last resort: restart the VNC server with matching geometry, e.g." >&2
  echo "$PROG:     tigervncserver -kill :1" >&2
  echo "$PROG:     tigervncserver :1 -localhost yes -geometry 720x1280 -depth 16" >&2
  return 1
}

if [ "$#" -gt 1 ]; then
  usage >&2
  exit 2
fi

case "${1:-}" in
  "")        ACTION="toggle" ;;
  status)    ACTION="status" ;;
  portrait)  ACTION="portrait" ;;
  landscape) ACTION="landscape" ;;
  -h|--help|help)
    usage
    exit 0
    ;;
  *)
    echo "$PROG: unknown argument: $1" >&2
    usage >&2
    exit 2
    ;;
esac

if ! command -v xrandr >/dev/null 2>&1; then
  die "xrandr not found (install x11-xserver-utils)"
fi

# Serialize the query->apply sequence so a double-clicked toggle cannot race
# itself (fd 9 is held until exit; the restarted tint2 closes it). The lock is
# per-user so a root-created lock file can never lock out "user".
if command -v flock >/dev/null 2>&1; then
  LOCK="/tmp/portrait-mode-$(id -un).lock"
  if ! ( : >> "$LOCK" ) 2>/dev/null; then
    die "cannot open lock file $LOCK"
  fi
  exec 9>>"$LOCK" || die "cannot open lock file $LOCK"
  flock -n 9 || die "another portrait-mode instance is running"
fi

if ! read_state; then
  die "$STATE_MSG"
fi

case "$ACTION" in
  status)
    printf 'Output: %s\nOrientation: %s (%s)\nResolution: %s\n' \
      "$OUT" "$ORIENT" "$ROT" "$RES"
    exit 0
    ;;
  toggle)
    if [ "$ORIENT" = "landscape" ]; then
      apply_orientation portrait
    else
      apply_orientation landscape
    fi
    exit $?
    ;;
  portrait|landscape)
    apply_orientation "$ACTION"
    exit $?
    ;;
esac
