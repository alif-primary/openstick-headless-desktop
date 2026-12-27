#!/usr/bin/env python3
"""Hardware simulator mocks for the OpenStick GUI scripts.

Implements fake nmcli, mmcli, iw, bluetoothctl, systemctl, hciconfig, sudo,
bluealsa-aplay, aplay, nm-connection-editor and xrandr against a JSON state
file (simulator/state.json). Output formats are tailored to what the four
manager scripts parse (labels, terse colon format, -g value-only output,
field order, exit codes); they are NOT byte-for-byte copies of the real tools.
"""
import fcntl
import json
import os
import re
import shutil
import sys
import tempfile
import time
import uuid

SIM_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(SIM_DIR, "state.json")
DEFAULT_STATE = os.path.join(SIM_DIR, "state.default.json")
LOCK_FILE = os.path.join(SIM_DIR, ".state.lock")
REQUIRED_SECTIONS = ("nm", "lte", "bt", "gpio", "gps")

SECRET_FIELDS = {"802-11-wireless-security.psk", "gsm.password"}


class StateError(RuntimeError):
    """Fatal configuration/state error (reported to stderr, exit 1)."""


# ---------------------------------------------------------------------------
# State handling
# - one advisory lock (.state.lock) guards every load-modify-save sequence
# - atomic write: temp file + os.replace
# - corrupt state.json is moved aside and reseeded from the default source
# ---------------------------------------------------------------------------

_lock_depth = 0
_lock_fd = None


class _StateLock:
    def __enter__(self):
        global _lock_depth, _lock_fd
        if _lock_depth == 0:
            fd = os.open(LOCK_FILE, os.O_RDWR | os.O_CREAT, 0o644)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
            except Exception:
                os.close(fd)
                raise
            _lock_fd = fd
        _lock_depth += 1
        return self

    def __exit__(self, exc_type, exc, tb):
        global _lock_depth, _lock_fd
        _lock_depth -= 1
        if _lock_depth <= 0 and _lock_fd is not None:
            fd = _lock_fd
            _lock_fd = None
            _lock_depth = 0
            try:
                fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)
        return False


def state_lock():
    """Reentrant (in-process) exclusive lock on simulator/.state.lock."""
    return _StateLock()


def _state_source():
    """State file used to seed (or reseed) state.json.

    SIMULATOR_STATE, when set, must name an existing file; a missing file is
    a hard error instead of silently falling back to state.default.json.
    """
    env = os.environ.get("SIMULATOR_STATE")
    if env:
        for cand in (env, os.path.join(SIM_DIR, env)):
            if os.path.isfile(cand):
                return os.path.abspath(cand)
        raise StateError(
            "SIMULATOR_STATE=%r: state file not found (looked for %r and %r)"
            % (env, env, os.path.join(SIM_DIR, env)))
    if not os.path.isfile(DEFAULT_STATE):
        raise StateError("default state file not found: %s" % DEFAULT_STATE)
    return DEFAULT_STATE


def _valid_state(data):
    return (isinstance(data, dict)
            and all(isinstance(data.get(k), dict) for k in REQUIRED_SECTIONS))


def _read_source():
    src = _state_source()
    try:
        with open(src, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise StateError("cannot read state source %s: %s" % (src, e))
    if not _valid_state(data):
        raise StateError("state source %s is missing required sections (%s)"
                         % (src, ", ".join(REQUIRED_SECTIONS)))
    return data


def _quarantine_corrupt(reason):
    stamp = time.strftime("%Y%m%d-%H%M%S")
    aside = "%s.corrupt-%s-%d" % (STATE_FILE, stamp, os.getpid())
    try:
        os.replace(STATE_FILE, aside)
    except OSError:
        try:
            os.unlink(STATE_FILE)
        except OSError:
            pass
        aside = "(removed)"
    sys.stderr.write(
        "mocklib: state file %s is corrupt (%s); moved aside to %s and "
        "reseeded from %s\n" % (STATE_FILE, reason, aside,
                                os.environ.get("SIMULATOR_STATE") or DEFAULT_STATE))


def load_state():
    with state_lock():
        # Validate SIMULATOR_STATE up front: a set-but-missing value is always
        # an error, even when an older state.json happens to exist.
        _state_source()
        if os.path.exists(STATE_FILE):
            try:
                with open(STATE_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except (OSError, ValueError) as e:
                _quarantine_corrupt(e)
            else:
                if _valid_state(data):
                    return data
                _quarantine_corrupt("missing required sections %s"
                                    % ", ".join(REQUIRED_SECTIONS))
        data = _read_source()
        save_state(data)
        return data


def save_state(state):
    with state_lock():
        d = os.path.dirname(STATE_FILE) or "."
        fd, tmp = tempfile.mkstemp(prefix=".state.", suffix=".tmp", dir=d)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                json.dump(state, f, indent=2)
                f.write("\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, STATE_FILE)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise


def _err(msg, rc=1):
    sys.stderr.write(msg.rstrip("\n") + "\n")
    return rc


def _out(lines):
    if isinstance(lines, str):
        lines = [lines]
    if lines:
        sys.stdout.write("\n".join(lines) + "\n")


# ---------------------------------------------------------------------------
# nmcli (satisfies scripts/wifi_manager.py and scripts/lte-manager.py)
# ---------------------------------------------------------------------------

def _nm_esc(value):
    """Escape a value for nmcli terse (-t) output; wifi_manager._nm_split
    unescapes backslash + next char and splits on unescaped ':'."""
    return str(value).replace("\\", "\\\\").replace(":", "\\:")


def _active_device(state, name):
    for dev, cn in state.get("nm", {}).get("active", {}).items():
        if cn == name:
            return dev
    return ""


def _conn_field(state, name, conn, field, show_secrets=False):
    f = field.lower()
    if f in ("name", "connection.id"):
        return name
    if f in ("type", "connection.type"):
        return conn.get("type", "")
    if f in ("uuid", "connection.uuid"):
        return conn.get("uuid", "")
    if f == "autoconnect":
        return conn.get("connection.autoconnect", "yes")
    if f in ("device", "general.device"):
        return _active_device(state, name) or "--"
    if f in ("state", "general.state"):
        return "activated" if _active_device(state, name) else "deactivated"
    base = f.split("[", 1)[0]
    if base in SECRET_FIELDS and not show_secrets:
        return "--"
    return conn.get(base, "")


def _wlan_status(state):
    nm = state.get("nm", {})
    radio = bool(nm.get("wifi_radio", True))
    conn = nm.get("active", {}).get("wlan0")
    if not radio:
        return "unavailable", "--"
    if conn:
        return "connected", conn
    return "disconnected", "--"


def _nm_dev_status(state, fields, terse):
    nm = state.get("nm", {})
    wstate, wconn = _wlan_status(state)
    rows = [("wlan0", wstate, wconn, "wifi"),
            ("lo", "connected", "lo", "loopback")]
    lines = []
    for dev, st, cn, dtype in rows:
        m = {"DEVICE": dev, "STATE": st, "CONNECTION": cn, "TYPE": dtype}
        vals = []
        for f in fields:
            v = m.get(f.upper(), "--")
            vals.append(_nm_esc(v) if terse else v)
        lines.append(":".join(vals) if terse else "\t".join(vals))
    _out(lines)
    return 0


def _wlan_ip4(state):
    nm = state.get("nm", {})
    if not nm.get("wifi_radio", True) or not nm.get("active", {}).get("wlan0"):
        return {}
    return nm.get("ip4") or {}


def _nm_dev_show(state, ifname, fields, terse, get_field, show_secrets):
    nm = state.get("nm", {})
    wlan = nm.get("wlan0", {})
    if ifname not in ("wlan0",):
        return _err("Error: device '%s' not found." % ifname, 10)
    if get_field is not None:
        fields = [get_field]
        get_mode = True
    else:
        get_mode = False
    if not fields:
        fields = ["GENERAL.DEVICE", "GENERAL.TYPE", "GENERAL.DRIVER",
                  "GENERAL.HWADDR"]
    wstate, wconn = _wlan_status(state)
    lines = []
    for field in fields:
        base = field.split("[", 1)[0]
        key = base.upper()
        ip = _wlan_ip4(state)
        indexed = False
        if key == "GENERAL.DEVICE":
            vals = ["wlan0"]
        elif key == "GENERAL.TYPE":
            vals = ["wifi"]
        elif key == "GENERAL.DRIVER":
            vals = [wlan.get("driver", "")]
        elif key == "GENERAL.HWADDR":
            vals = [wlan.get("hwaddr", "")]
        elif key == "GENERAL.STATE":
            code = {"connected": "100 (connected)",
                    "disconnected": "30 (disconnected)",
                    "unavailable": "20 (unavailable)"}.get(wstate, "30 (disconnected)")
            vals = [code]
        elif key == "GENERAL.CONNECTION":
            vals = [wconn]
        elif key == "IP4.ADDRESS":
            vals = [ip["address"]] if ip.get("address") else []
            indexed = True
        elif key == "IP4.GATEWAY":
            vals = [ip["gateway"]] if ip.get("gateway") else []
        elif key == "IP4.DNS":
            vals = [d for d in ip.get("dns", []) if d]
            indexed = True
        else:
            vals = [""]
        if get_mode:
            for v in vals:
                lines.append(v)
            if not vals:
                lines.append("")
            break
        if not vals:
            continue  # unset IP4.* prints nothing so parsers skip it
        for idx, v in enumerate(vals, 1):
            name = "%s[%d]" % (base, idx) if indexed else base
            if terse:
                lines.append("%s:%s" % (name, _nm_esc(v)))
            else:
                lines.append("%s: %s" % (name, v))
    _out(lines)
    return 0


def _nm_dev_wifi_list(state, fields, terse):
    nm = state.get("nm", {})
    if not nm.get("wifi_radio", True):
        return _err("Error: Wi-Fi is not enabled", 1)
    if not fields:
        fields = ["IN-USE", "SSID", "SIGNAL", "SECURITY"]
    active_name = nm.get("active", {}).get("wlan0")
    active_ssid = ""
    if active_name:
        active_ssid = nm.get("connections", {}).get(active_name, {}).get(
            "802-11-wireless.ssid", "")
    aps = sorted(nm.get("aps", []), key=lambda a: -int(a.get("signal", 0)))
    lines = []
    for ap in aps:
        inuse = "*" if active_ssid and ap.get("ssid") == active_ssid else ""
        freq = ap.get("freq", "")
        row = {
            "IN-USE": inuse,
            "SSID": ap.get("ssid", ""),
            "SIGNAL": str(ap.get("signal", 0)),
            "SECURITY": ap.get("security", ""),
            "CHAN": str(ap.get("chan", "")),
            "FREQ": (freq + " MHz") if freq else "",
            "RATE": ap.get("rate", ""),
            "BSSID": ap.get("bssid", ""),
            "MODE": "Infrastructure",
            "BARS": "",
            "DEVICE": "wlan0",
            "ACTIVE": "yes" if inuse else "no",
        }
        vals = [row.get(f.upper(), "") for f in fields]
        if terse:
            lines.append(":".join(_nm_esc(v) for v in vals))
        else:
            lines.append("  ".join(vals))
    _out(lines)
    return 0


def _nm_dev(state, sub, terse, fields, get_field, show_secrets):
    if not sub:
        return _err("Error: not enough arguments for 'dev'.", 2)
    action = sub[0]
    rest = sub[1:]
    if action == "status":
        return _nm_dev_status(state, fields or ["DEVICE", "STATE", "CONNECTION"], terse)
    if action == "show":
        ifname = rest[0] if rest else "wlan0"
        return _nm_dev_show(state, ifname, fields, terse, get_field, show_secrets)
    if action == "wifi" and rest and rest[0] == "list":
        return _nm_dev_wifi_list(state, fields, terse)
    if action == "disconnect":
        ifname = rest[0] if rest else "wlan0"
        nm = state.get("nm", {})
        if ifname != "wlan0":
            return _err("Error: device '%s' not found." % ifname, 10)
        active = nm.get("active", {})
        if ifname not in active:
            return _err("Error: device '%s' is not active." % ifname, 10)
        active.pop(ifname, None)
        save_state(state)
        _out("Device '%s' successfully disconnected." % ifname)
        return 0
    return _err("Error: invalid device command.", 2)


def _unquote(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        inner = value[1:-1]
        out = []
        i = 0
        while i < len(inner):
            if inner[i] == "\\" and i + 1 < len(inner):
                out.append(inner[i + 1])
                i += 2
            else:
                out.append(inner[i])
                i += 1
        return "".join(out)
    return value


def _nm_con_show(state, rest, terse, fields, get_field, show_secrets):
    active_only = "--active" in rest
    names = [x for x in rest if not x.startswith("-")]
    name = names[0] if names else None
    nm = state.get("nm", {})
    conns = nm.get("connections", {})
    active = nm.get("active", {})

    if name is not None:
        conn = conns.get(name)
        if conn is None:
            return _err("Error: %s - no such connection profile." % name, 10)
        if get_field is not None:
            v = _conn_field(state, name, conn, get_field, show_secrets)
            _out([v])
            return 0
        if not fields:
            fields = ["connection.id", "connection.uuid", "connection.type",
                      "connection.autoconnect"]
        lines = []
        for f in fields:
            v = _conn_field(state, name, conn, f, show_secrets)
            if v == "" and terse:
                v = "--"
            lines.append("%s:%s" % (f, _nm_esc(v)) if terse else "%s: %s" % (f, v))
        _out(lines)
        return 0

    if active_only:
        if not fields:
            fields = ["NAME", "TYPE", "DEVICE"]
        lines = []
        for dev, cname in active.items():
            conn = conns.get(cname, {})
            vals = []
            for f in fields:
                v = _conn_field(state, cname, conn, f, show_secrets)
                if f.upper() == "DEVICE":
                    v = dev
                if v == "" and terse:
                    v = "--"
                vals.append(_nm_esc(v) if terse else v)
            lines.append(":".join(vals) if terse else "\t".join(vals))
        _out(lines)
        return 0

    if not fields:
        fields = ["NAME", "UUID", "TYPE", "DEVICE"]
    lines = []
    for cname, conn in conns.items():
        vals = []
        for f in fields:
            v = _conn_field(state, cname, conn, f, show_secrets)
            if v == "" and terse:
                v = "--"
            vals.append(_nm_esc(v) if terse else v)
        lines.append(":".join(vals) if terse else "\t".join(vals))
    _out(lines)
    return 0


def _nm_con_add(state, rest):
    ctype = None
    name = None
    settings = {}
    i = 0
    while i < len(rest):
        tok = rest[i]
        if tok == "type" and i + 1 < len(rest):
            t = rest[i + 1]
            ctype = {"wifi": "802-11-wireless", "wifi-psk": "802-11-wireless"}.get(t, t)
            i += 2
        elif tok == "con-name" and i + 1 < len(rest):
            name = rest[i + 1]
            i += 2
        elif tok == "ifname" and i + 1 < len(rest):
            settings["802-11-wireless.ifname"] = rest[i + 1]
            i += 2
        elif tok == "ssid" and i + 1 < len(rest):
            settings["802-11-wireless.ssid"] = rest[i + 1]
            i += 2
        elif i + 1 < len(rest) and not tok.startswith("-"):
            settings[tok.lower()] = rest[i + 1]
            i += 2
        else:
            i += 1
    if not name or not ctype:
        return _err("Error: <name> and <type> are required for 'con add'.", 2)
    conns = state["nm"].setdefault("connections", {})
    if name in conns:
        return _err("Error: connection '%s' already exists." % name, 2)
    conn = {"type": ctype, "uuid": str(uuid.uuid4())}
    if ctype == "802-11-wireless":
        conn.update({
            "connection.autoconnect": "yes",
            "connection.autoconnect-priority": "0",
            "802-11-wireless.ssid": "",
            "802-11-wireless.band": "",
            "802-11-wireless.mode": "infrastructure",
            "802-11-wireless.channel": "0",
            "802-11-wireless.ifname": "wlan0",
            "802-11-wireless-security.key-mgmt": "",
            "802-11-wireless-security.psk": "",
        })
    conn.update(settings)
    conn["type"] = ctype
    conns[name] = conn
    save_state(state)
    _out("Connection '%s' (%s) successfully added." % (name, conn["uuid"]))
    return 0


def _nm_con_edit(state, name):
    conns = state["nm"].get("connections", {})
    conn = conns.get(name)
    if conn is None:
        return _err("Error: unknown connection '%s'." % name, 10)
    pending = {}
    try:
        script = sys.stdin.read()
    except Exception:
        script = ""
    saved = False
    for raw in script.splitlines():
        line = raw.strip()
        if not line:
            continue
        parts = line.split(None, 1)
        cmd = parts[0]
        arg = parts[1] if len(parts) > 1 else ""
        if cmd == "set":
            kv = arg.split(None, 1)
            if len(kv) >= 1 and kv[0]:
                pending[kv[0].lower()] = _unquote(kv[1]) if len(kv) > 1 else ""
        elif cmd == "save":
            conn.update(pending)
            pending = {}
            save_state(state)
            saved = True
            _out("Connection '%s' (%s) successfully updated." % (name, conn.get("uuid", "")))
        elif cmd in ("quit", "exit"):
            break
        # other interactive commands are ignored by the simulator
    return 0


def _nm_con(state, sub, terse, fields, get_field, show_secrets):
    if not sub:
        return _err("Error: not enough arguments for 'con'.", 2)
    action = sub[0]
    rest = sub[1:]
    if action == "show":
        return _nm_con_show(state, rest, terse, fields, get_field, show_secrets)
    if action == "modify":
        if len(rest) < 3:
            return _err("Error: needs <name> <setting>.<property> <value>.", 2)
        name, pairs = rest[0], rest[1:]
        if len(pairs) % 2:
            return _err("Error: invalid <setting>.<property> <value> pair.", 2)
        conns = state["nm"].get("connections", {})
        conn = conns.get(name)
        if conn is None:
            return _err("Error: unknown connection '%s'." % name, 10)
        for k, v in zip(pairs[0::2], pairs[1::2]):
            conn[k.lower()] = v
        save_state(state)
        _out("Connection '%s' (%s) successfully modified." % (name, conn.get("uuid", "")))
        return 0
    if action == "up":
        name = rest[0] if rest else ""
        conn = state["nm"].get("connections", {}).get(name)
        if conn is None:
            return _err("Error: unknown connection '%s'." % name, 10)
        ctype = conn.get("type", "")
        if ctype == "802-11-wireless":
            if not state["nm"].get("wifi_radio", True):
                return _err("Error: Connection activation failed: Wi-Fi is disabled", 4)
            device = "wlan0"
        elif ctype == "gsm":
            device = conn.get("connection.interface-name") or "wwan0"
        else:
            device = "eth0"
        state["nm"].setdefault("active", {})[device] = name
        save_state(state)
        _out("Connection successfully activated (D-Bus active path: "
             "/org/freedesktop/NetworkManager/ActiveConnection/1)")
        return 0
    if action == "down":
        name = rest[0] if rest else ""
        if name not in state["nm"].get("connections", {}):
            return _err("Error: unknown connection '%s'." % name, 10)
        active = state["nm"].get("active", {})
        devs = [d for d, c in active.items() if c == name]
        if not devs:
            return _err("Error: '%s' is not an active connection." % name, 10)
        for d in devs:
            active.pop(d, None)
        save_state(state)
        _out("Connection '%s' successfully deactivated (D-Bus active path: "
             "/org/freedesktop/NetworkManager/ActiveConnection/1)" % name)
        return 0
    if action == "add":
        return _nm_con_add(state, rest)
    if action == "edit":
        name = rest[0] if rest else ""
        return _nm_con_edit(state, name)
    if action == "delete":
        name = rest[0] if rest else ""
        conns = state["nm"].get("connections", {})
        conn = conns.get(name)
        if conn is None:
            return _err("Error: unknown connection '%s'." % name, 10)
        conns.pop(name, None)
        active = state["nm"].get("active", {})
        for d in [d for d, c in active.items() if c == name]:
            active.pop(d, None)
        save_state(state)
        _out("Connection '%s' (%s) successfully deleted." % (name, conn.get("uuid", "")))
        return 0
    return _err("Error: invalid connection command.", 2)


def _nm_radio(state, sub):
    if not sub or sub[0] != "wifi":
        return _err("Error: invalid radio command.", 2)
    nm = state["nm"]
    if len(sub) == 1:
        _out("enabled" if nm.get("wifi_radio", True) else "disabled")
        return 0
    action = sub[1]
    if action == "off":
        nm["wifi_radio"] = False
        active = nm.get("active", {})
        conns = nm.get("connections", {})
        for d in [d for d, c in active.items()
                  if conns.get(c, {}).get("type") == "802-11-wireless"]:
            active.pop(d, None)
        save_state(state)
        return 0
    if action == "on":
        nm["wifi_radio"] = True
        save_state(state)
        return 0
    return _err("Error: invalid radio state '%s'." % action, 2)


def _nmcli(args):
    terse = False
    get_field = None
    fields = None
    show_secrets = False
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-t", "--terse"):
            terse = True
            i += 1
        elif a in ("-s", "--show-secrets", "--secrets"):
            show_secrets = True
            i += 1
        elif a in ("-g", "--get-values"):
            if i + 1 >= len(args):
                return _err("Error: missing argument for '-g'.", 2)
            get_field = args[i + 1]
            i += 2
        elif a.startswith("--get-values="):
            get_field = a.split("=", 1)[1]
            i += 1
        elif a in ("-f", "--fields"):
            if i + 1 >= len(args):
                return _err("Error: missing argument for '-f'.", 2)
            fields = [f for f in args[i + 1].split(",") if f]
            i += 2
        elif a.startswith("--fields="):
            fields = [f for f in a.split("=", 1)[1].split(",") if f]
            i += 1
        elif a.startswith("-"):
            i += 1
        else:
            break
    cmd = args[i:]
    if not cmd:
        return _err("Error: no command specified.", 2)
    obj = cmd[0]
    sub = cmd[1:]
    state = load_state()
    if obj == "radio":
        return _nm_radio(state, sub)
    if obj in ("dev", "device"):
        return _nm_dev(state, sub, terse, fields, get_field, show_secrets)
    if obj in ("con", "connection"):
        return _nm_con(state, sub, terse, fields, get_field, show_secrets)
    return _err("Error: invalid command '%s'." % obj, 2)


# ---------------------------------------------------------------------------
# iw (satisfies wifi_manager.regulatory_domain / link_info)
# ---------------------------------------------------------------------------

def _iw(args):
    state = load_state()
    if args[:2] == ["reg", "get"]:
        country = state.get("iw", {}).get("country", "BD")
        _out([
            "global",
            "country %s: DFS-UNSET" % country,
            "\t(2402 - 2472 @ 40), (N/A, 20), (N/A)",
            "\t(5170 - 5250 @ 80), (N/A, 20), (N/A)",
            "\t(5735 - 5835 @ 80), (N/A, 20), (N/A)",
        ])
        return 0
    if len(args) >= 3 and args[0] == "dev" and args[2] == "link":
        dev = args[1]
        if dev != "wlan0":
            return _err("command failed: No such device (-19)", 1)
        nm = state.get("nm", {})
        cname = nm.get("active", {}).get("wlan0")
        if not nm.get("wifi_radio", True) or not cname:
            _out("Not connected.")
            return 0
        conn = nm.get("connections", {}).get(cname)
        if not conn or conn.get("type") != "802-11-wireless":
            _out("Not connected.")
            return 0
        ssid = conn.get("802-11-wireless.ssid", "")
        ap = next((a for a in nm.get("aps", []) if a.get("ssid") == ssid), {})
        bssid = ap.get("bssid", "02:11:22:33:44:55")
        freq = ap.get("freq", "2437")
        pct = int(ap.get("signal", 60))
        dbm = int(round(pct / 2.0)) - 100
        rate = ap.get("rate", "72.2 MBit/s")
        _out([
            "Connected to %s (on %s)" % (bssid, dev),
            "\tSSID: %s" % ssid,
            "\tfreq: %s" % freq,
            "\tsignal: %d dBm" % dbm,
            "\ttx bitrate: %s" % rate,
        ])
        return 0
    return _err("command failed: Not supported (-95)", 1)


# ---------------------------------------------------------------------------
# mmcli (satisfies lte-manager.py field()/scan/SIM/ssd parsers)
# ---------------------------------------------------------------------------

MM_MODEM_PATH = "/org/freedesktop/ModemManager1/Modem/0"
MM_SIM_PATH = "/org/freedesktop/ModemManager1/SIM/0"

_DEFAULT_SCAN = [
    {"code": "47001", "name": "Grameenphone", "status": "current"},
    {"code": "47002", "name": "Robi", "status": "available"},
    {"code": "47003", "name": "Banglalink", "status": "available"},
    {"code": "47004", "name": "Teletalk", "status": "available"},
    {"code": "47007", "name": "Airtel", "status": "available"},
    {"code": "310410", "name": "AT&T", "status": "available"},
]


def _mm_kv(key, value):
    # Every field line contains '|' followed by whitespace then "key: value"
    # (lte-manager.field uses re.search(r"\|\s*KEY:\s*(.+)", text)).
    return "           | %26s: %s" % (key, value)


def _mm_modem_dump(state):
    lte = state.get("lte", {})
    mod = lte.get("modem", {})
    sim = lte.get("sim", {})
    present = bool(sim.get("present"))
    mstate = lte.get("state", "registered") if present else lte.get("state", "failed")
    freason = lte.get("failed_reason", "none") if present else lte.get("failed_reason", "sim-missing")
    if present and mstate == "registered" and freason == "none":
        pass
    allowed = lte.get("allowed", "3g|4g")
    preferred = lte.get("preferred", "4g")
    sig = lte.get("signal")
    quality = "0% (unknown)"
    if sig:
        try:
            rssi = int(float(str(sig.get("rssi", "")).split()[0]))
            quality = "%d%% (recent)" % max(0, min(100, 2 * (rssi + 100)))
        except (ValueError, IndexError):
            quality = "0% (unknown)"
    lines = ["  -------------------------"]
    lines.append("  General  |                   dbus path: %s" % MM_MODEM_PATH)
    lines.append(_mm_kv("equipment id", mod.get("equipment id", "")))
    lines.append(_mm_kv("manufacturer", mod.get("manufacturer", "")))
    lines.append(_mm_kv("model", mod.get("model", "")))
    lines.append(_mm_kv("firmware revision", mod.get("firmware revision", "")))
    lines.append(_mm_kv("h/w revision", mod.get("h/w revision", "")))
    lines.append(_mm_kv("supported", "gsm-umts, lte"))
    lines.append(_mm_kv("current", "gsm-umts, lte"))
    lines.append(_mm_kv("primary port", mod.get("primary port", "ttyUSB2 (at)")))
    lines.append("  -------------------------")
    lines.append("  Status   |                      state: %s" % mstate)
    lines.append(_mm_kv("failed reason", freason))
    lines.append(_mm_kv("power state", "on"))
    lines.append(_mm_kv("signal quality", quality))
    lines.append("  -------------------------")
    lines.append("  3GPP     |                       imei: %s" % mod.get("equipment id", ""))
    if present:
        lines.append(_mm_kv("operator id", sim.get("operator id", "")))
        lines.append(_mm_kv("operator name", sim.get("operator name", "")))
        lines.append(_mm_kv("registration", lte.get("registration", "home")))
    lines.append("  -------------------------")
    lines.append("  Modes    |                 allowed: %s" % allowed)
    lines.append(_mm_kv("preferred", preferred))
    lines.append(_mm_kv("current modes", "allowed: %s; preferred: %s"
                        % (allowed.replace("|", ", "), preferred)))
    if present:
        lines.append("  -------------------------")
        lines.append("  SIM      |                   dbus path: %s" % MM_SIM_PATH)
    gps = state.get("gps", {})
    caps = gps.get("capabilities", "gps-raw, gps-nmea, agps-msa, agps-msb")
    lines.append("  -------------------------")
    lines.append("  Location | %26s: %s" % ("capabilities", caps))
    lines.append(_mm_kv("enabled", "gps-nmea" if gps.get("enabled") else "(none)"))
    return "\n".join(lines)


def _mm_sim_dump(state):
    sim = state.get("lte", {}).get("sim", {})
    lines = ["  -------------------------"]
    lines.append("  SIM      |                   dbus path: %s" % MM_SIM_PATH)
    lines.append(_mm_kv("sim identifier", sim.get("sim identifier", "")))
    lines.append(_mm_kv("imsi", sim.get("imsi", "")))
    lines.append(_mm_kv("iccid", sim.get("iccid", "")))
    lines.append(_mm_kv("eid", sim.get("eid", "")))
    lines.append(_mm_kv("operator name", sim.get("operator name", "")))
    lines.append(_mm_kv("operator id", sim.get("operator id", "")))
    lines.append(_mm_kv("sim state", sim.get("sim state", "ready")))
    lines.append(_mm_kv("pin state", sim.get("pin state", "ready")))
    return "\n".join(lines)


def _mm_signal_dump(state):
    sig = state.get("lte", {}).get("signal")
    if not sig:
        return None
    lines = ["  -------------------------"]
    lines.append("  Signal  |   refresh rate: 0")
    lines.append(_mm_kv("rssi", sig.get("rssi", "")))
    lines.append(_mm_kv("rsrq", sig.get("rsrq", "")))
    lines.append(_mm_kv("rsrp", sig.get("rsrp", "")))
    lines.append(_mm_kv("sinr", sig.get("sinr", "")))
    return "\n".join(lines)


def _mm_scan_dump(state):
    nets = state.get("lte", {}).get("scan") or _DEFAULT_SCAN
    lines = ["  -------------------------"]
    for i, net in enumerate(nets):
        prefix = "  3GPP scan  |" if i == 0 else "             |"
        lines.append("%s %s | %s | %s" % (prefix, net.get("code", ""),
                                           net.get("name", "unknown"),
                                           net.get("status", "available")))
    return "\n".join(lines)


_FIX_KEYS = (("latitude", "lat"), ("longitude", "lon", "lng"),
             ("altitude", "alt"), ("speed",), ("heading", "course"),
             ("time", "timestamp"), ("satellites", "sats"))


def _fix_value(fix, names):
    for name in names:
        val = fix.get(name)
        if val is not None and val != "":
            return val
    return None


def _mm_location_dump(state):
    gps = state.get("gps", {})
    fix = gps.get("fix") or {}
    lines = ["  -------------------------"]
    lines.append("  Modem location | 3GPP location: (none)")
    if not fix:
        lines.append("                 | GPS location: (none)")
        return "\n".join(lines)
    lines.append("                 | GPS location: ")
    lines.append("                 |      NMEA traces: (none)")
    lines.append("                 |      Raw: (none)")
    lines.append("                 |      Additional: ")
    pairs = []
    for names in _FIX_KEYS:
        val = _fix_value(fix, names)
        if val is not None:
            pairs.append("(%s, '%s')" % (names[0], val))
    if pairs:
        lines.append("                 |          gps: [%s]" % ", ".join(pairs))
    return "\n".join(lines)


def _mm_command_dump(command):
    m = re.search(r'AT\+CUSD=1,"([^"]*)"', command or "")
    code = m.group(1) if m else ""
    if m:
        if code == "*100#":
            text = "Your balance is Tk 50.00. Valid till 30 Dec 2026."
        else:
            text = "Request %s completed successfully." % code
        resp = '+CUSD: 0,"%s",15' % text
    else:
        resp = "OK"
    lines = ["  -------------------------"]
    lines.append("  General  |      command: %s" % command)
    lines.append(_mm_kv("timeout", "5"))
    lines.append(_mm_kv("state", "sent"))
    lines.append("  -------------------------")
    lines.append("  Response  |   response: %s" % resp)
    return "\n".join(lines)


def _mmcli(args):
    modem = None
    sim = None
    pin = None
    allowed = None
    command = None
    scan = False
    signal_get = False
    location_get = False
    loc_enable = False
    loc_disable = False
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-m", "--modem") and i + 1 < len(args):
            modem = args[i + 1]
            i += 2
        elif a.startswith("--modem="):
            modem = a.split("=", 1)[1]
            i += 1
        elif re.match(r"^-m\d+$", a):
            modem = a[2:]
            i += 1
        elif a == "--sim" and i + 1 < len(args):
            sim = args[i + 1]
            i += 2
        elif a.startswith("--sim="):
            sim = a.split("=", 1)[1]
            i += 1
        elif a == "--pin" and i + 1 < len(args):
            pin = args[i + 1]
            i += 2
        elif a.startswith("--pin="):
            pin = a.split("=", 1)[1]
            i += 1
        elif a.startswith("--set-allowed-modes="):
            allowed = a.split("=", 1)[1]
            i += 1
        elif a.startswith("--command="):
            command = a.split("=", 1)[1]
            i += 1
        elif a == "--3gpp-scan":
            scan = True
            i += 1
        elif a == "--signal-get":
            signal_get = True
            i += 1
        elif a == "--location-get":
            location_get = True
            i += 1
        elif a in ("--location-enable-gps", "--location-enable-gps-raw",
                   "--location-enable-gps-nmea", "--location-enable-gps-agps",
                   "--location-enable-3gpp"):
            loc_enable = True
            i += 1
        elif a in ("--location-disable-gps", "--location-disable-gps-raw",
                   "--location-disable-gps-nmea", "--location-disable-gps-agps",
                   "--location-disable-3gpp"):
            loc_disable = True
            i += 1
        else:
            i += 1
    if modem not in (None, "0"):
        return _err("error: couldn't find modem", 1)
    state = load_state()
    lte = state.setdefault("lte", {})
    sim_state = lte.setdefault("sim", {})
    present = bool(sim_state.get("present"))
    gps = state.setdefault("gps", {})

    if loc_enable or loc_disable:
        gps["enabled"] = bool(loc_enable)
        save_state(state)
        _out("successfully %s location in '%s'"
             % ("enabled" if loc_enable else "disabled", MM_MODEM_PATH))
        return 0

    if location_get:
        if not gps.get("enabled"):
            return _err("error: couldn't get location info: Location unavailable", 1)
        _out(_mm_location_dump(state))
        return 0

    if sim is not None:
        if not present or sim != "0":
            return _err("error: couldn't find SIM", 1)
        if pin is not None:
            sim_state["pin_submitted"] = pin
            if sim_state.get("sim state") == "locked":
                if pin == str(sim_state.get("pin", "1234")):
                    sim_state["sim state"] = "ready"
                    sim_state["pin state"] = "ready"
                    save_state(state)
                    _out("successfully sent PIN code to the SIM")
                    return 0
                save_state(state)
                return _err("error: couldn't send PIN code to the SIM: Wrong PIN", 1)
            save_state(state)
            _out("successfully sent PIN code to the SIM")
            return 0
        _out(_mm_sim_dump(state))
        return 0

    if signal_get:
        dump = _mm_signal_dump(state)
        if dump is None:
            return _err("error: couldn't get signal info: Not supported", 1)
        _out(dump)
        return 0

    if scan:
        if not present:
            time.sleep(0.2)
            return _err("error: couldn't scan networks in the modem: Not enabled", 1)
        time.sleep(1.0)
        _out(_mm_scan_dump(state))
        return 0

    if allowed is not None:
        toks = [t for t in re.split(r"[|,]", allowed) if t]
        if not toks or any(t not in ("2g", "3g", "4g") for t in toks):
            return _err("error: invalid allowed modes: '%s'" % allowed, 1)
        lte["allowed"] = "|".join(toks)
        save_state(state)
        _out("successfully set allowed modes in '%s'" % MM_MODEM_PATH)
        return 0

    if command is not None:
        if not present:
            return _err("error: couldn't send command to the modem: Not enabled", 1)
        _out(_mm_command_dump(command))
        return 0

    _out(_mm_modem_dump(state))
    return 0


# ---------------------------------------------------------------------------
# bluetoothctl / hciconfig / systemctl / bluealsa-aplay / aplay
# ---------------------------------------------------------------------------

_UUID_NAMES = {
    "00001108": "Headset",
    "0000110a": "Audio Source",
    "0000110b": "Audio Sink",
    "0000110c": "A/V Remote Control Target",
    "0000110d": "Advanced Audio Distribution",
    "0000110e": "A/V Remote Control",
    "0000111e": "Handsfree",
    "0000111f": "Handsfree AG",
}


def _bt_yesno(v):
    return "yes" if v else "no"


def _bt_find(state, mac):
    devs = state["bt"].setdefault("devices", {})
    m = mac.upper()
    if m in devs:
        return m, devs[m]
    for k in devs:
        if k.upper() == m:
            return k, devs[k]
    return m, None


def _bt_show(state):
    c = state["bt"].get("controller", {})
    dt = int(c.get("discoverable_timeout", 180))
    pt = int(c.get("pairable_timeout", 0))
    lines = [
        "Controller %s (public)" % c.get("address", "11:22:33:44:55:66"),
        "\tManufacturer: 0x005d (93)",
        "\tVersion: 0x0b (11)",
        "\tName: %s" % c.get("name", "openstick"),
        "\tAlias: %s" % c.get("alias", c.get("name", "openstick")),
        "\tClass: %s" % c.get("class", "0x00000000"),
        "\tPowered: %s" % _bt_yesno(c.get("powered", True)),
        "\tDiscoverable: %s" % c.get("discoverable", "no"),
        "\tDiscoverableTimeout: 0x%08x (%d)" % (dt, dt),
        "\tPairable: %s" % c.get("pairable", "yes"),
        "\tPairableTimeout: 0x%08x (%d)" % (pt, pt),
        "\tModalias: %s" % c.get("modalias", "usb:v1D6Bp0246d0542"),
        "\tDiscovering: no",
        "\tRoles: central",
        "\tRoles: peripheral",
    ]
    _out(lines)


def _bt_info(state, mac):
    m, d = _bt_find(state, mac)
    if d is None:
        return _err("Device %s not found" % m, 1)
    lines = [
        "Device %s (public)" % m,
        "\tName: %s" % d.get("name", m),
        "\tAlias: %s" % d.get("alias", d.get("name", m)),
        "\tClass: %s" % d.get("class", "0x00000000"),
    ]
    if d.get("icon"):
        lines.append("\tIcon: %s" % d["icon"])
    lines += [
        "\tPaired: %s" % _bt_yesno(d.get("paired")),
        "\tTrusted: %s" % _bt_yesno(d.get("trusted")),
        "\tBlocked: %s" % _bt_yesno(d.get("blocked")),
        "\tConnected: %s" % _bt_yesno(d.get("connected")),
        "\tLegacyPairing: no",
    ]
    for u in d.get("uuids", []):
        label = _UUID_NAMES.get(u[:8].lower(), "Vendor specific")
        lines.append("\tUUID: %-30s (%s)" % (label, u))
    lines.append("\tModalias: bluetooth:v003Dp0001d0001")
    if d.get("rssi") is not None:
        lines.append("\tRSSI: %s" % d["rssi"])
    _out(lines)
    return 0


def _btctl(args):
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--version":
            _out("bluetoothctl: 5.66")
            return 0
        if a.startswith("--timeout="):
            i += 1
            continue
        if a == "--timeout" and i + 1 < len(args):
            i += 2
            continue
        break
    cmd = args[i:]
    if not cmd:
        return _err("Invalid command", 1)
    state = load_state()
    bt = state["bt"]
    c = bt.setdefault("controller", {})
    devs = bt.setdefault("devices", {})
    verb = cmd[0]
    rest = cmd[1:]

    if verb == "show":
        _bt_show(state)
        return 0
    if verb == "devices":
        flt = rest[0] if rest else ""
        lines = []
        for mac, d in devs.items():
            if flt == "Paired" and not d.get("paired"):
                continue
            if flt == "Trusted" and not d.get("trusted"):
                continue
            if flt == "Connected" and not d.get("connected"):
                continue
            lines.append("Device %s %s" % (mac.upper(),
                                           d.get("name") or d.get("alias") or mac))
        _out(lines)
        return 0
    if verb == "info":
        if not rest:
            return _err("Invalid command", 1)
        return _bt_info(state, rest[0])
    if verb == "power":
        action = rest[0] if rest else ""
        if action not in ("on", "off"):
            return _err("Invalid command", 1)
        c["powered"] = action == "on"
        if action == "off":
            for d in devs.values():
                d["connected"] = False
        save_state(state)
        _out("Changing power %s succeeded" % action)
        return 0
    if verb == "discoverable":
        action = rest[0] if rest else ""
        if action not in ("on", "off"):
            return _err("Invalid command", 1)
        c["discoverable"] = action
        save_state(state)
        _out("Changing discoverable %s succeeded" % action)
        return 0
    if verb == "discoverable-timeout":
        val = rest[0] if rest else ""
        if not val.isdigit():
            return _err("Failed to set discoverable-timeout: Invalid argument", 1)
        c["discoverable_timeout"] = int(val)
        save_state(state)
        _out("Changing discoverable-timeout %s succeeded" % val)
        return 0
    if verb == "pairable":
        action = rest[0] if rest else ""
        if action not in ("on", "off"):
            return _err("Invalid command", 1)
        c["pairable"] = action
        save_state(state)
        _out("Changing pairable %s succeeded" % action)
        return 0
    if verb == "pairable-timeout":
        val = rest[0] if rest else ""
        if not val.isdigit():
            return _err("Failed to set pairable-timeout: Invalid argument", 1)
        c["pairable_timeout"] = int(val)
        save_state(state)
        _out("Changing pairable-timeout %s succeeded" % val)
        return 0
    if verb == "scan":
        action = rest[0] if rest else ""
        if action == "on":
            lines = ["Discovery started",
                     "[CHG] Controller %s Discovering: yes" % c.get("address", "11:22:33:44:55:66")]
            for item in bt.get("scan", []):
                mac = item.get("mac", "").upper()
                name = item.get("name", mac)
                lines.append("[NEW] Device %s %s" % (mac, name))
                if mac and mac not in devs:
                    devs[mac] = {"name": name, "alias": name, "class": "0x00000000",
                                 "icon": "", "paired": False, "trusted": False,
                                 "blocked": False, "connected": False,
                                 "rssi": None, "uuids": []}
            lines.append("[CHG] Controller %s Discovering: no" % c.get("address", "11:22:33:44:55:66"))
            save_state(state)
            time.sleep(0.2)
            _out(lines)
            return 0
        _out("Discovery stopped")
        return 0
    if verb in ("pair", "trust", "untrust", "connect", "disconnect", "remove",
                "block", "unblock"):
        if not rest:
            return _err("Invalid command", 1)
        m, d = _bt_find(state, rest[0])
        if verb == "pair":
            if d is None:
                return _err("Device %s not available" % m, 1)
            d["paired"] = True
            save_state(state)
            _out(["Attempting to pair with %s" % m, "Pairing successful"])
            return 0
        if verb in ("trust", "untrust"):
            if d is None:
                return _err("Device %s not available" % m, 1)
            d["trusted"] = verb == "trust"
            save_state(state)
            _out("Changing %s %s succeeded" % (m, verb))
            return 0
        if verb == "connect":
            if d is None:
                return _err("Device %s not available" % m, 1)
            if d.get("blocked"):
                _out("Failed to connect: org.bluez.Error.Blocked")
                return 1
            d["connected"] = True
            save_state(state)
            _out("Connection successful")
            return 0
        if verb == "disconnect":
            if d is None:
                return _err("Device %s not available" % m, 1)
            d["connected"] = False
            save_state(state)
            _out("Successful disconnected")
            return 0
        if verb == "remove":
            if d is None:
                return _err("Device %s not available" % m, 1)
            # _bt_find already returns the stored key on a case-insensitive match
            key = next((k for k in devs if k.upper() == m.upper()), m)
            devs.pop(key, None)
            save_state(state)
            _out("Device has been removed")
            return 0
        if verb in ("block", "unblock"):
            if d is None:
                return _err("Device %s not available" % m, 1)
            d["blocked"] = verb == "block"
            save_state(state)
            _out("Changing %s %sed succeeded" % (m, verb))
            return 0
    if verb == "set-alias":
        if len(rest) < 2:
            return _err("Invalid command", 1)
        m, d = _bt_find(state, rest[0])
        if d is None:
            return _err("Device %s not available" % m, 1)
        d["alias"] = " ".join(rest[1:])
        save_state(state)
        _out("Changing %s alias succeeded" % m)
        return 0
    return _err("Invalid command", 1)


def _systemctl(args):
    opts = [a for a in args if a.startswith("-")]
    rest = [a for a in args if not a.startswith("-")]
    if not rest:
        return _err("systemctl: missing unit name", 1)
    if rest[0] != "is-active":
        return _err("systemctl: unsupported command '%s'" % rest[0], 1)
    state = load_state()
    unit = rest[1] if len(rest) > 1 else ""
    svc = state.get("services", {})
    status = svc.get(unit, "inactive")
    if "--quiet" in opts or "-q" in opts:
        return 0 if status == "active" else 3
    _out(status)
    return 0 if status == "active" else 3


def _hciconfig(args):
    rest = [a for a in args if not a.startswith("-")]
    dev = rest[0] if rest else "hci0"
    if dev != "hci0":
        return _err("%s: No such device" % dev, 1)
    state = load_state()
    c = state.get("bt", {}).get("controller", {})
    powered = bool(c.get("powered", True))
    addr = c.get("address", "11:22:33:44:55:66")
    lines = [
        "hci0:\tType: Primary  Bus: UART",
        "\tBD Address: %s  ACL MTU: 1021:8  SCO MTU: 64:1" % addr,
    ]
    if powered:
        lines.append("\tUP RUNNING PSCAN ISCAN")
        lines.append("\tRX bytes:1234 acl:10 sco:0 events:100 errors:0")
        lines.append("\tTX bytes:5678 acl:10 sco:0 commands:100 errors:0")
    else:
        lines.append("\tDOWN")
        lines.append("\tRX bytes:0 acl:0 sco:0 events:0 errors:0")
        lines.append("\tTX bytes:0 acl:0 sco:0 commands:0 errors:0")
    _out(lines)
    return 0


def _bluealsa_aplay(args):
    state = load_state()
    devs = state.get("bt", {}).get("devices", {})
    if "-L" in args or "--list-pcms" in args:
        lines = []
        for mac, d in devs.items():
            if d.get("connected") or any(u.lower().startswith("0000110b")
                                         for u in d.get("uuids", [])):
                lines.append("bluealsa:DEV=%s,PROFILE=a2dp" % mac.upper())
        _out(lines)
        return 0
    return 0


def _aplay(args):
    files = [a for a in args if not a.startswith("-")]
    path = files[-1] if files else ""
    if not path:
        return _err("aplay: usage: aplay [OPTIONS]... [FILE]...", 1)
    if not os.path.isfile(path):
        return _err("aplay: main:830: audio open error: No such file or directory: "
                    "%s" % path, 1)
    _out("Playing WAVE '%s' : Signed 16 bit Little Endian, Rate 44100 Hz, Mono" % path)
    return 0


def _nm_connection_editor(args):
    time.sleep(1)
    return 0


# ---------------------------------------------------------------------------
# xrandr (portrait_mode.sh: --query, --output VNC-0 --rotate left|right|...)
# ---------------------------------------------------------------------------

def _xrandr_size(orientation):
    if orientation in ("left", "right"):
        return 720, 1280
    return 1280, 720


def _xrandr_query(state):
    display = state.setdefault("display", {})
    orient = display.get("orientation", "normal")
    w, h = _xrandr_size(orient)
    rot_token = "" if orient == "normal" else " " + orient
    geometry = "%dx%d+0+0" % (w, h)
    lines = [
        "Screen 0: minimum 32 x 32, current %d x %d, maximum 32768 x 32768" % (w, h),
        "VNC-0 connected primary %s%s (normal left inverted right x axis y axis) 0mm x 0mm"
        % (geometry, rot_token),
    ]
    modes = [("1280x720", "60.00"), ("1024x768", "60.00"),
             ("800x600", "60.00"), ("720x1280", "60.00")]
    cur = "%dx%d" % (w, h)
    for mode, rate in modes:
        flags = ""
        if mode == cur:
            flags += "*"
        if mode == "1280x720":
            flags += "+"
        if flags:
            lines.append("   %-12s %s%s" % (mode, rate, flags))
        else:
            lines.append("   %-12s %s" % (mode, rate))
    _out(lines)


def _xrandr(args):
    state = load_state()
    if not args or args in (["--query"], ["-q"]):
        _xrandr_query(state)
        return 0
    output = None
    rotate = None
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--output" and i + 1 < len(args):
            output = args[i + 1]
            i += 2
        elif a.startswith("--output="):
            output = a.split("=", 1)[1]
            i += 1
        elif a == "--rotate" and i + 1 < len(args):
            rotate = args[i + 1]
            i += 2
        elif a.startswith("--rotate="):
            rotate = a.split("=", 1)[1]
            i += 1
        else:
            return _err("xrandr: error: unsupported argument '%s'" % a, 1)
    if output is None or rotate is None:
        return _err("xrandr: error: only --query or --output VNC-0 --rotate ROT are supported", 1)
    if output != "VNC-0":
        return _err("xrandr: error: no output named '%s'" % output, 1)
    if rotate not in ("normal", "left", "right", "inverted"):
        return _err("xrandr: error: invalid rotation '%s'" % rotate, 1)
    state.setdefault("display", {})["orientation"] = rotate
    save_state(state)
    return 0


# ---------------------------------------------------------------------------
# sudo: only re-execs simulator/bin mocks, and only when SIMULATOR=1
# ---------------------------------------------------------------------------

_SUDO_FLAGS_NOARG = {"-n", "-E", "-H", "-P", "-S", "-k", "-K",
                     "--non-interactive", "--preserve-env"}
_SUDO_FLAGS_ARG = {"-u", "-g", "-p", "-C", "-U", "-r", "-t", "-D", "-h",
                   "--user", "--group", "--prompt", "--chdir", "--host"}


def _sudo(args):
    if os.environ.get("SIMULATOR") != "1":
        return _err("sudo (simulator mock): refusing to run - SIMULATOR=1 is not set. "
                    "Launch the GUI via simulator/run-sim.sh.", 1)
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            i += 1
            break
        if not a.startswith("-") or a == "-":
            break
        if a in _SUDO_FLAGS_NOARG:
            i += 1
            continue
        if a in _SUDO_FLAGS_ARG:
            if i + 1 >= len(args):
                return _err("sudo (simulator mock): option '%s' requires an argument" % a, 1)
            i += 2
            continue
        if any(a.startswith(f + "=") for f in _SUDO_FLAGS_ARG if f.startswith("--")):
            i += 1
            continue
        return _err("sudo (simulator mock): unsupported option '%s'" % a, 1)
    while i < len(args) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", args[i]):
        i += 1  # skip leading VAR=value assignments
    cmd = args[i:]
    if not cmd:
        return _err("sudo (simulator mock): no command specified", 1)
    program = cmd[0]
    bin_dir = os.path.realpath(os.path.join(SIM_DIR, "bin"))
    if os.sep in program or (os.altsep and os.altsep in program):
        path = program if os.path.isabs(program) else os.path.abspath(program)
        resolved = os.path.realpath(path)
        if not os.path.isfile(resolved):
            return _err("sudo (simulator mock): refusing %r: %s is not a simulator mock"
                        % (program, resolved), 1)
    else:
        found = shutil.which(program)
        if found is None:
            return _err("sudo (simulator mock): command not found: %s" % program, 127)
        resolved = os.path.realpath(found)
    if os.path.dirname(resolved) != bin_dir:
        return _err("sudo (simulator mock): refusing to run %r (%s): only mock commands "
                    "from simulator/bin are allowed; real system commands are blocked "
                    "(run via simulator/run-sim.sh)" % (program, resolved), 1)
    try:
        os.execv(resolved, cmd)
    except OSError as e:
        return _err("sudo (simulator mock): %s: %s" % (program, e.strerror or e), 127)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

_HANDLERS = {
    "nmcli": _nmcli,
    "mmcli": _mmcli,
    "iw": _iw,
    "bluetoothctl": _btctl,
    "systemctl": _systemctl,
    "hciconfig": _hciconfig,
    "sudo": _sudo,
    "bluealsa-aplay": _bluealsa_aplay,
    "aplay": _aplay,
    "nm-connection-editor": _nm_connection_editor,
    "xrandr": _xrandr,
}


def main(name, args):
    fn = _HANDLERS.get(name)
    if fn is None:
        return _err("mocklib: unknown command '%s'" % name, 127)
    try:
        with state_lock():
            return fn(list(args))
    except StateError as e:
        return _err("simulator: %s" % e, 1)
    except BrokenPipeError:
        return 0
    except Exception as e:
        return _err("%s: simulator error: %s" % (name, e), 1)

