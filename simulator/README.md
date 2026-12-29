# OpenStick Hardware Simulator

A mock hardware layer for the OpenStick yad GUI scripts (`scripts/wifi_manager.py`,
`scripts/lte-manager.py`, `scripts/bt_manager.py`, `scripts/gpio_manager.py`,
`scripts/gps_manager.py`).
It lets you run and test those scripts under WSL2 (Debian 13, WSLg) without
the real OpenStick device. Mocks are plain Python shims in `simulator/bin/`
that are placed first in `PATH`; they read and mutate `simulator/state.json`.

The mock output formats are matched to the parsers in the five scripts (nmcli
`-t`/`-g` fields, mmcli `| key: value` and location fields, bluetoothctl
`info`/`show` lines, gpiod v2 calls) rather than being exact copies of the real
tools.

## Prerequisites

- WSL2 with Debian 13 and WSLg (or any X display), Python 3.
- yad (same 0.40 series as the device):

```bash
sudo apt install -y yad
```

The display rotation test for `scripts/portrait_mode.sh` uses the mocked
`xrandr`.

## Quick start

From `simulator/`:

```bash
./run-sim.sh --reset lte      # restore default state, then launch LTE manager
./run-sim.sh wifi             # Wi-Fi manager
./run-sim.sh bt               # Bluetooth manager
./run-sim.sh gpio             # GPIO manager
./run-sim.sh gps              # GPS manager
./run-sim.sh --reset          # restore state.json and exit
```

If `./run-sim.sh` is not executable (for example on a filesystem without exec
bits), invoke it through bash from the repo root instead:

```bash
bash simulator/run-sim.sh --reset lte
```

The shims in `simulator/bin/` must be executable; `run-sim.sh` chmods them
and exits with an error if any shim still lacks the exec bit. On such
filesystems use WSL's native filesystem (e.g. `~/openstick`) or `bash
simulator/run-sim.sh`.

`run-sim.sh` resolves its own directory, makes `bin/*` executable and checks
`test -x` for every shim, prepends `simulator/bin` to `PATH`, sets `DISPLAY`
(default `:0`), sets `OPENSTICK_MBPI_XML=simulator/fixtures/serviceproviders.xml`,
exports `SIMULATOR=1` (required by the mock `sudo` and `gpiod`), puts
`simulator/` on `PYTHONPATH` (for the mock `gpiod` module) and runs the
script from `scripts/`.

## State

- `state.default.json` - seed state (Wi-Fi connected to TestNet, LTE registered
  on Grameenphone with a SIM present, two paired Bluetooth devices, GPIO lines,
  GPS disabled with a sample fix in the `gps` section).
- `state.json` - live state. Created on first use; every mock command that
  changes something rewrites it atomically (temp file + `os.replace`) under an
  exclusive `fcntl.flock` on `simulator/.state.lock`. **`state.json` is
  gitignored** (local/generated); regenerate it with `--reset`. If it becomes
  unreadable/corrupt or loses a required section, the next mock command moves
  it aside to `state.json.corrupt-<timestamp>-<pid>`, warns on stderr, and
  reseeds from the default source.
- `state.nosim.json` - the LTE modem with no SIM (`mmcli --sim=0` fails with
  `error: couldn't find SIM`, modem state `failed` / `sim-missing`); its `gps`
  section is the same disabled configuration with a sample fix.

Both seed files include a `gps` section (`enabled: false`, `capabilities`, and
a sample `fix` with latitude/longitude/altitude/speed/heading/time/satellites).
Running `Start GPS` in the manager (or `mmcli --location-enable-gps`) flips
`gps.enabled` in `state.json`; the status then renders the parsed fix.

Reset to defaults:

```bash
./run-sim.sh --reset
```

Reset to the no-SIM state, then launch the LTE manager:

```bash
SIMULATOR_STATE=state.nosim.json ./run-sim.sh --reset lte
```

`SIMULATOR_STATE` can be a path relative to the current directory, relative
to `simulator/`, or absolute. `--reset` validates the target name first, then
atomically replaces `state.json` with the chosen file (copy to a temp file in
`simulator/` + `mv`); if a target follows `--reset` it is launched, otherwise
the script exits. If `SIMULATOR_STATE` is set but the file does not exist the
command fails with `SIMULATOR_STATE ... state file not found` (exit 1) and
leaves `state.json` untouched - it never silently falls back to defaults.

`SIMULATOR_STATE` only chooses the seed file: the mock commands always read
and write `state.json`. Once `state.json` exists, running a mock without
`--reset` keeps using the existing `state.json` even if `SIMULATOR_STATE` is
set (only a missing `state.json` or `--reset` reads the seed). A missing
`SIMULATOR_STATE` file is still reported as an error by the mocks.

## Mocked commands

`simulator/bin/` contains shims for:

| Command | Behaviour |
| --- | --- |
| `nmcli` | `dev wifi list`, `dev status`, `dev show`, `dev disconnect`, `con show [--active]`, `con add/modify/edit/up/down/delete`, `radio wifi [on|off]`; saved profiles and active connection live in `state.json` |
| `mmcli` | `-m 0` modem dump (includes the `Location` `capabilities:` / `enabled:` block from state), `--sim=0` SIM dump, `--signal-get`, `--3gpp-scan` (~1 s, 5 BD operators + AT&T), `--pin=`, `--set-allowed-modes=`, `--command=AT+CUSD=1,...`, `--location-get` (fails with `error: couldn't get location info: Location unavailable` until GPS is enabled), `--location-enable-gps` / `--location-disable-gps` (source-specific variants `--location-enable-gps-raw`, `--location-enable-gps-nmea`, `--location-disable-gps-raw`, `--location-disable-gps-nmea`, etc. are accepted and toggle `gps.enabled`) |
| `iw` | `reg get` (country BD), `dev wlan0 link` |
| `bluetoothctl` | `show`, `devices [Paired|Trusted|Connected]`, `info`, `--version`, `power`, `discoverable`, `discoverable-timeout`, `pairable`, `pairable-timeout`, `scan on` (`--timeout=N` accepted), `pair`, `trust`/`untrust`, `connect`/`disconnect`, `remove`, `set-alias`, `block`/`unblock` |
| `systemctl` | `is-active <unit>` for the five Bluetooth-related units (all `active` by default) |
| `hciconfig` | `hci0` block, `UP RUNNING` when the mock controller is powered |
| `sudo` | requires `SIMULATOR=1`; strips `-n`, `-E`, `-u/--user <user>`, `-g/--group <group>`, `--`, skips leading `VAR=value` assignments; resolves the command via `PATH` and refuses (exit 1) anything whose realpath is not a shim inside `simulator/bin/` (so `sudo /usr/bin/id` or `sudo ls` are blocked). Re-execs the allowed mock with the same environment |
| `bluealsa-aplay` | `-L` lists fake A2DP PCMs (every device advertising the A2DP Sink UUID, even if currently disconnected) |
| `aplay` | accepts an existing file and exits 0; missing file or no file exits 1 |
| `nm-connection-editor` | sleeps 1 s, exits 0 |
| `xrandr` | `--query` (TigerVNC-style `VNC-0`), `--output VNC-0 --rotate` with `normal`, `left`, `right` or `inverted`; other args exit 1 with `xrandr: error: ...` |

## GPIO

`gpio_manager.py` does `import gpiod` (libgpiod v2 API). `simulator/gpiod.py`
is a mock module (put on `PYTHONPATH` by `run-sim.sh`) implementing only the
calls the script uses: `gpiod.Chip(path)`, `chip.get_info()`,
`chip.get_line_info(offset)`, `gpiod.LineSettings(...)`,
`gpiod.line.Direction.INPUT/OUTPUT`, `chip.request_lines(...)`,
`request.get_value/set_value/release`, `chip.close()`.

Fake chips are `/dev/gpiochip0` and `/dev/gpiochip1` (32 lines each) and
`/dev/gpiochip2` (8 lines). Line usage and values come from `state.json`
(`gpio.chips`); on gpiochip0 line 2 is kernel-owned so the refusal logic is
exercised. The module also makes `os.path.exists("/dev/gpiochipN")` return
true so `gpio_manager.overview()` lists the chips even though the `/dev`
nodes do not exist.

The mock `gpiod` raises `RuntimeError` if `SIMULATOR=1` is not set when a chip
is opened, and it shares `mocklib`'s state file, lock, and corrupt-state
recovery. Do not launch it via `sudo python3` or `python3 -I`: both drop the
`SIMULATOR`/`PYTHONPATH`/`OPENSTICK_MBPI_XML` environment that `run-sim.sh`
sets up.

## Notes

- `scripts/lte-manager.py` reads the provider database path from
  `OPENSTICK_MBPI_XML` (default unchanged:
  `/usr/share/mobile-broadband-provider-info/serviceproviders.xml`).
  `simulator/fixtures/serviceproviders.xml` is the unmodified
  `serviceproviders.xml` from Debian trixie package
  `mobile-broadband-provider-info` version `20250613-2` (`apt-get download
  mobile-broadband-provider-info` + `dpkg-deb -x`).
- The mock `sudo` only re-execs shims in `simulator/bin/`, requires
  `SIMULATOR=1`, and refuses real system commands or absolute paths outside
  `simulator/bin/`. It is still only meant to be used through `run-sim.sh`.
