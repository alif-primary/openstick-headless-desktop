#!/usr/bin/env bash
# usage: run-sim.sh [--reset] wifi|lte|bt|gpio|gps [args...]
#
# Runs the OpenStick yad GUI scripts against the hardware simulator in this
# directory instead of real hardware. --reset restores state.json from
# state.default.json (or $SIMULATOR_STATE if set); with a target it restores
# and then launches, without a target it just restores and exits.
#
# If ./run-sim.sh is not executable (e.g. filesystem without exec bits), run
# it as: bash simulator/run-sim.sh [--reset] <target> [args...]
set -u

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Make the shims executable; fail loudly if the filesystem refuses exec bits.
chmod +x "$DIR/bin/"* 2>/dev/null || true
for shim in "$DIR/bin/"*; do
  if [ ! -x "$shim" ]; then
    echo "run-sim.sh: cannot chmod '$shim' - filesystem may not support exec bits; run via 'bash simulator/run-sim.sh [--reset] <target>'" >&2
    exit 1
  fi
done

RESET=0
if [ "${1:-}" = "--reset" ]; then
  RESET=1
  shift
fi

# Validate the target BEFORE touching state.json (so --reset bogus is a no-op).
TARGET="${1:-}"
case "$TARGET" in
  wifi) SCRIPT="wifi_manager.py" ;;
  lte)  SCRIPT="lte-manager.py" ;;
  bt)   SCRIPT="bt_manager.py" ;;
  gpio) SCRIPT="gpio_manager.py" ;;
  gps)  SCRIPT="gps_manager.py" ;;
  "")
    if [ "$RESET" = 1 ]; then
      SCRIPT=""
    else
      echo "usage: run-sim.sh [--reset] wifi|lte|bt|gpio|gps [args...]" >&2
      exit 2
    fi
    ;;
  *)
    echo "usage: run-sim.sh [--reset] wifi|lte|bt|gpio|gps [args...]" >&2
    exit 2
    ;;
esac

if [ "$RESET" = 1 ]; then
  STATE_SRC="$DIR/state.default.json"
  if [ -n "${SIMULATOR_STATE:-}" ]; then
    case "$SIMULATOR_STATE" in
      /*) STATE_SRC="$SIMULATOR_STATE" ;;
      *)
        if [ -f "$PWD/$SIMULATOR_STATE" ]; then
          STATE_SRC="$PWD/$SIMULATOR_STATE"
        elif [ -f "$DIR/$SIMULATOR_STATE" ]; then
          STATE_SRC="$DIR/$SIMULATOR_STATE"
        else
          STATE_SRC="$SIMULATOR_STATE"
        fi
        ;;
    esac
  fi
  if [ ! -f "$STATE_SRC" ]; then
    if [ -n "${SIMULATOR_STATE:-}" ]; then
      echo "run-sim.sh: SIMULATOR_STATE state file not found: $SIMULATOR_STATE" >&2
    else
      echo "run-sim.sh: state source not found: $STATE_SRC" >&2
    fi
    exit 1
  fi
  # Atomic replace: copy to a temp file next to state.json, then mv.
  TMP="$DIR/.state.reset.$$"
  if ! cp -f "$STATE_SRC" "$TMP"; then
    rm -f "$TMP"
    exit 1
  fi
  if ! mv -f "$TMP" "$DIR/state.json"; then
    rm -f "$TMP"
    exit 1
  fi
  if [ -z "$SCRIPT" ]; then
    exit 0
  fi
fi

# TARGET was validated above and is non-empty here (empty + --reset exited).
shift

export PATH="$DIR/bin:${PATH:-}"
export DISPLAY="${DISPLAY:-:0}"
export OPENSTICK_MBPI_XML="$DIR/fixtures/serviceproviders.xml"
export SIMULATOR=1
export PYTHONPATH="$DIR${PYTHONPATH:+:$PYTHONPATH}"

cd "$DIR/../scripts" || exit 1
exec python3 "$SCRIPT" "$@"
