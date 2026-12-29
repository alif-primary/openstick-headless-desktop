#!/usr/bin/env python3
"""GPS Manager for OpenStick - Quectel EC25 GPS/location via ModemManager + yad."""
import os, re, subprocess, tempfile

os.environ.setdefault("DISPLAY", ":1")

ROW_W = 24
NO_DATA = ("", "(none)", "none", "n/a", "na", "unknown", "(unknown)", "--", "[]")

LOC_ALIASES = {
    "latitude": "latitude", "lat": "latitude",
    "longitude": "longitude", "lon": "longitude", "lng": "longitude",
    "altitude": "altitude", "alt": "altitude",
    "speed": "speed",
    "heading": "heading", "direction": "heading", "bearing": "heading",
    "time": "time", "timestamp": "time", "date": "time",
    "datetime": "time", "date_time": "time", "utc_time": "time", "gps_time": "time",
    "satellites": "satellites", "satellites_in_view": "satellites",
    "satellites_used": "satellites", "sats": "satellites",
}

# Tuple style: gps: [(latitude, '23.81'), (longitude, '90.41'), ...]
TUPLE_RE = re.compile(
    r"\(\s*([A-Za-z][A-Za-z0-9 _-]*?)\s*,\s*"
    r"(?:'([^']*)'|\"([^\"]*)\"|([^()]*?))\s*\)")
# Line style: latitude: 23.81 (optionally after mmcli's '|' column)
LINE_RE = re.compile(r"^([A-Za-z][A-Za-z0-9 _/-]*?)\s*:\s*(.*?)\s*$")

def run(cmd, timeout=12, stderr=False):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout, text=True, errors="replace")
        out = re.sub(r"\x1b\[[0-9;]*[mK]", "", p.stdout)
        if stderr:
            err = re.sub(r"\x1b\[[0-9;]*[mK]", "", p.stderr).strip()
            if p.returncode != 0 and err:
                out = (out.rstrip() + "\n" + err).strip()
        return out, p.returncode
    except Exception as e:
        return str(e), 1

def yad(args, timeout=180):
    try:
        p = subprocess.run(["yad", *args], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout, text=True, errors="replace")
        return p.stdout, p.returncode, p.stderr
    except Exception as e:
        return "", 1, str(e)

def show(msg, title="GPS Manager", kind="info"):
    kind = "error" if kind == "error" else "info"
    yad(["--" + kind, "--no-markup", "--title=" + title, "--width=480",
         "--text=" + msg, "--button=OK:0"], timeout=300)

def field(text, key):
    # Matches both "  | key: value" (modern mmcli) and "  key: value" (older).
    m = re.search(r"(?:^|\|)\s*" + re.escape(key) + r":\s*(.*)$", text or "", re.M)
    return m.group(1).strip() if m else None

def mval(text, key):
    v = field(text, key)
    return v if v not in (None, "") else "n/a"

def oneline(text, limit=300):
    t = " | ".join(l.strip() for l in (text or "").strip().splitlines() if l.strip())
    if len(t) > limit:
        t = t[-limit:]
    return t or "(no output)"

def row(label, value):
    return "%-*s%s" % (ROW_W, label + ":", value)

def _num(v):
    return bool(re.fullmatch(r"[-+]?\d+(?:\.\d+)?", (v or "").strip()))

def _clean_val(v):
    v = str(v if v is not None else "").strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        v = v[1:-1].strip()
    v = v.rstrip(",").strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        v = v[1:-1].strip()
    return v

def _loc_key(key):
    return LOC_ALIASES.get(re.sub(r"[\s-]+", "_", (key or "").strip().lower()))

def parse_location(text):
    """Parse mmcli --location-get output. Tolerates tuple and line styles.

    Returns (fix, unknown_lines): fix maps canonical keys
    (latitude/longitude/altitude/speed/heading/time/satellites) to strings;
    unknown_lines holds non-empty lines that look like data we did not parse.
    """
    text = text or ""
    fix = {}
    unknown = []
    for m in TUPLE_RE.finditer(text):
        key = _loc_key(m.group(1))
        raw = next((g for g in m.groups()[1:] if g is not None), "")
        val = _clean_val(raw)
        if key and val.lower() not in NO_DATA and key not in fix:
            fix[key] = val
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or set(line) <= set("-| ="):
            continue
        body = line.split("|", 1)[1].strip() if "|" in line else line
        if not body:
            continue
        m = LINE_RE.match(body)
        if not m:
            if TUPLE_RE.search(body):
                continue
            unknown.append(body)
            continue
        key = _loc_key(m.group(1))
        val = _clean_val(m.group(2))
        if key:
            if val.lower() not in NO_DATA and key not in fix:
                fix[key] = val
        elif TUPLE_RE.search(m.group(2)):
            continue
        elif val.lower() not in NO_DATA:
            unknown.append(body)
    return fix, unknown

def format_fix(fix):
    out = []
    out.append(row("Latitude", fix.get("latitude", "n/a")))
    out.append(row("Longitude", fix.get("longitude", "n/a")))
    for key, label, unit in (("altitude", "Altitude", "m"),
                             ("speed", "Speed", "km/h"),
                             ("heading", "Heading", "deg"),
                             ("time", "Date/time", ""),
                             ("satellites", "Satellites in view", "")):
        if key in fix:
            v = fix[key]
            if unit and _num(v):
                v = v + " " + unit
            out.append(row(label, v))
    lat, lon = fix.get("latitude"), fix.get("longitude")
    if _num(lat) and _num(lon):
        lat, lon = lat.strip(), lon.strip()
        out.append(row("Map (OSM)",
                       "https://www.openstreetmap.org/?mlat=%s&mlon=%s#map=16/%s/%s"
                       % (lat, lon, lat, lon)))
        out.append(row("Map (Google)", "https://maps.google.com/?q=%s,%s" % (lat, lon)))
    return out

def status_text():
    modem, modem_rc = run(["mmcli", "-m", "0"], stderr=True)
    loc, loc_rc = run(["mmcli", "-m", "0", "--location-get"], stderr=True)
    sim, sim_rc = run(["mmcli", "-m", "0", "--sim=0"], stderr=True) if modem_rc == 0 else ("", 1)
    caps = field(modem, "capabilities") if modem_rc == 0 else None
    enabled_field = field(modem, "enabled") if modem_rc == 0 else None
    fix, unknown = parse_location(loc) if (modem_rc == 0 and loc_rc == 0) else ({}, [])
    lines = []
    lines.append("=== MODEM (ModemManager) ===")
    if modem_rc != 0:
        lines.append(row("Modem detected", "no"))
        lines.append("No modem detected (mmcli -m 0 exit %d): %s" % (modem_rc, oneline(modem)))
        lines.append("GPS controls need the Quectel EC25 modem (mmcli -m 0).")
    else:
        lines.append(row("Modem detected", "yes"))
        lines.append(row("Manufacturer", mval(modem, "manufacturer")))
        lines.append(row("Model", mval(modem, "model")))
        lines.append(row("Firmware revision", mval(modem, "firmware revision")))
        imei = field(modem, "equipment id") or field(modem, "imei")
        lines.append(row("Equipment ID (IMEI)", imei or "n/a"))
        lines.append(row("State", mval(modem, "state")))
        if sim_rc == 0:
            sim_txt = "present (not needed for GPS; AGPS needs mobile data)"
        else:
            sim_txt = "not detected (GPS still works without a SIM; AGPS needs mobile data)"
        lines.append(row("SIM", sim_txt))
    lines.append("")
    lines.append("=== GPS / LOCATION ===")
    if modem_rc != 0:
        lines.append("GPS unavailable: no modem detected (mmcli -m 0 exit %d)." % modem_rc)
        lines.append("  Start GPS / Stop GPS will explain this until the modem appears.")
    else:
        gps_supported = True
        if caps is not None:
            low = caps.lower()
            gps_supported = ("gps" in low or "agps" in low)
        if enabled_field is not None:
            en = enabled_field.strip()
            gps_enabled = bool(en) and en.lower() not in (
                "(none)", "none", "disabled", "no", "false", "0")
        else:
            gps_enabled = (loc_rc == 0)
        if loc_rc == 0 and (fix or "gps" in (enabled_field or "").lower()):
            gps_enabled = True
        if not gps_supported:
            lines.append(row("GPS state", "unsupported by this modem"))
        else:
            lines.append(row("GPS state", "enabled" if gps_enabled else "disabled"))
        if caps is None:
            cap_txt = "not reported by mmcli"
        else:
            cap_txt = caps or "(none)"
        lines.append(row("Location capabilities", cap_txt))
        if enabled_field is not None:
            lines.append(row("Enabled sources", enabled_field or "(none)"))
        if not gps_supported:
            lines.append("  This modem does not report a gps/agps location source.")
        elif not gps_enabled:
            lines.append("  Use 'Start GPS' to enable the GPS receiver.")
        else:
            if fix:
                lines.extend(format_fix(fix))
            elif unknown:
                lines.append("  GPS enabled, but the location block format was not recognized.")
                lines.append("  Raw Location block (mmcli -m 0 --location-get):")
                for u in unknown[:16]:
                    lines.append("    " + u)
                if len(unknown) > 16:
                    lines.append("    ... (+%d more lines)" % (len(unknown) - 16))
            else:
                lines.append("  Searching for satellites (no fix yet)...")
                lines.append("  Cold start can take a few minutes outdoors with a clear sky view.")
            if loc_rc != 0:
                lines.append("  Location query failed (mmcli --location-get exit %d): %s"
                             % (loc_rc, oneline(loc)))
    lines.append("")
    lines.append("Notes: GPS works without a SIM; assisted GPS (AGPS) needs mobile data.")
    return "\n".join(lines) + "\n"

def modem_present():
    out, rc = run(["mmcli", "-m", "0"], stderr=True)
    return rc == 0, out, rc

def _gps_supported(modem):
    caps = field(modem, "capabilities")
    if caps is None:
        return True
    low = caps.lower()
    return ("gps" in low or "agps" in low)

def set_gps(enable):
    title = "Start GPS" if enable else "Stop GPS"
    ok, modem, rc = modem_present()
    if not ok:
        show("No modem detected (mmcli -m 0 exit %d):\n%s\n\n"
             "Cannot %s GPS without the Quectel EC25 modem."
             % (rc, oneline(modem, 400), "start" if enable else "stop"),
             title=title, kind="error")
        return
    if enable and not _gps_supported(modem):
        show("GPS is not supported by this modem.\n\nLocation capabilities: %s"
             % (field(modem, "capabilities") or "(none)"), title=title, kind="error")
        return
    flag = "--location-enable-gps" if enable else "--location-disable-gps"
    out, rc = run(["sudo", "-n", "mmcli", "-m", "0", flag], timeout=20, stderr=True)
    note = ""
    if rc != 0 and re.search(r"unknown option|invalid option|unrecognized|usage:", out, re.I):
        # Some ModemManager versions only know the per-source flags.
        action = "enable" if enable else "disable"
        alts = ["--location-%s-gps-raw" % action, "--location-%s-gps-nmea" % action]
        res = []
        rc = 0
        for alt in alts:
            o, r = run(["sudo", "-n", "mmcli", "-m", "0", alt], timeout=20, stderr=True)
            res.append("%s exit %d: %s" % (alt, r, oneline(o)))
            rc = rc or r
        out = "\n".join(res)
        note = "\n(used source-specific flags; %s was not accepted)" % flag
    good = rc == 0
    show("%s GPS (mmcli exit %d)%s\n\n%s"
         % ("Start" if enable else "Stop", rc, note, oneline(out, 500)),
         title=title, kind="info" if good else "error")

def main():
    while True:
        text = status_text()
        height = max(260, min(640, 48 + 15 * len(text.splitlines())))
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write(text)
            path = f.name
        try:
            p = subprocess.run([
                "yad", "--text-info", "--title=GPS Manager",
                "--fontname=Monospace 9", "--width=1260", "--height=%d" % height,
                "--filename=" + path, "--buttons-layout=center",
                "--button=Start GPS:2", "--button=Stop GPS:3",
                "--button=Refresh:4", "--button=Close:0",
            ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            rc = p.returncode
        except Exception as e:
            show("Could not open GPS Manager window: %s" % e, kind="error")
            return
        finally:
            try: os.unlink(path)
            except OSError: pass
        if rc in (0, 1, 252):
            return
        try:
            if rc == 2:
                set_gps(True)
            elif rc == 3:
                set_gps(False)
            elif rc == 4:
                continue
        except Exception as e:
            show("Unexpected error: %s" % e, kind="error")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        show("Unexpected error: %s" % e, kind="error")
