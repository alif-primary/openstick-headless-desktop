#!/usr/bin/env python3
"""Wi-Fi Manager for OpenStick - scan, join & manage Wi-Fi via nmcli + yad.

Scope: the wlan0 Wi-Fi interface and type 802-11-wireless profiles ONLY.
No other interfaces, connection types or radios are read or changed here.
"""
import os, signal, subprocess, sys

os.environ.setdefault("DISPLAY", ":1")
os.environ["PATH"] = os.environ.get("PATH", "") + ":/usr/sbin:/sbin"

WIFI_IFACE = "wlan0"
WIFI_TYPE = "802-11-wireless"
STATUS_FILE = "/tmp/wifi-manager-status.txt"
SAVED_FIELDS = ["NAME", "TYPE", "AUTOCONNECT", "802-11-wireless.ssid",
                "802-11-wireless.band", "802-11-wireless.mode",
                "802-11-wireless-security.key-mgmt",
                "connection.autoconnect-priority"]
ACTIVE_FIELDS = ["802-11-wireless.ssid", "802-11-wireless.mode",
                 "802-11-wireless.band", "802-11-wireless.channel",
                 "802-11-wireless-security.key-mgmt",
                 "connection.autoconnect", "connection.uuid"]
BAND_NAMES = {"bg": "2.4 GHz", "a": "5 GHz", "6": "6 GHz"}

def run(cmd, timeout=25, input_text=None):
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, errors="replace",
                             start_new_session=True)
    except Exception as e:
        return "", 1, str(e)
    try:
        out, err = p.communicate(input=input_text, timeout=timeout)
        return out.strip(), p.returncode, err.strip()
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except Exception:
            try: p.kill()
            except Exception: pass
        try:
            p.stdin.close()
            p.stdout.close()
            p.stderr.close()
        except Exception:
            pass
        return "", 124, "timed out after %d s" % timeout
    except Exception as e:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except Exception:
            pass
        try:
            p.stdin.close()
            p.stdout.close()
            p.stderr.close()
        except Exception:
            pass
        return "", 1, str(e)

def yad(*args, timeout=180):
    try:
        return subprocess.run(["yad", *args], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(args, 1, stdout="",
                                           stderr="yad timed out after %d s" % timeout)
    except Exception as e:
        return subprocess.CompletedProcess(args, 1, stdout="", stderr=str(e))

def message(msg, title="Wi-Fi Manager"):
    yad("--info", "--title=" + title, "--no-markup", "--width=450", "--text=" + msg,
        "--button=OK:0")

def _nm_split(line):
    """Split an nmcli terse (-t) line on unescaped ':' separators."""
    fields, cur, i = [], [], 0
    while i < len(line):
        ch = line[i]
        if ch == "\\" and i + 1 < len(line):
            cur.append(line[i + 1])
            i += 2
        elif ch == ":":
            fields.append("".join(cur))
            cur = []
            i += 1
        else:
            cur.append(ch)
            i += 1
    fields.append("".join(cur))
    return fields

def _val(value, fallback="n/a"):
    v = (value or "").strip()
    if not v or v == "--":
        return fallback
    return v

def _clip(value, width):
    value = value or ""
    if len(value) <= width:
        return value
    return value[:max(0, width - 2)] + ".."

def _band_name(band):
    b = (band or "").strip()
    return BAND_NAMES.get(b.lower(), b or "-")

def scan():
    out, rc, _ = run(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY",
                      "dev", "wifi", "list", "--rescan", "yes"], timeout=30)
    nets = {}
    for line in out.splitlines():
        # nmcli -t escapes ':' and '\' in values; _nm_split undoes that.
        parts = _nm_split(line)
        if len(parts) < 4:
            continue
        cur, ssid, sig, sec = parts[0], parts[1], parts[2], parts[3]
        if not ssid or ssid == "--":
            continue
        try: sig = int(sig)
        except ValueError: sig = 0
        if ssid not in nets or sig > nets[ssid][0] or cur == "*":
            nets[ssid] = (sig, sec, cur == "*")
    return sorted(nets.items(), key=lambda x: -x[1][0])

def device_info():
    info = {"state": "", "connection": "", "driver": "", "hwaddr": ""}
    out, rc, _ = run(["nmcli", "-t", "-f", "DEVICE,STATE,CONNECTION", "dev", "status"],
                     timeout=15)
    if rc == 0:
        for line in out.splitlines():
            f = _nm_split(line)
            if len(f) >= 3 and f[0] == WIFI_IFACE:
                info["state"], info["connection"] = f[1], f[2]
                break
    out, rc, _ = run(["nmcli", "-t", "-f", "GENERAL.DRIVER,GENERAL.HWADDR",
                      "dev", "show", WIFI_IFACE], timeout=15)
    if rc == 0:
        for line in out.splitlines():
            f = _nm_split(line)
            if len(f) >= 2 and f[0] == "GENERAL.DRIVER":
                info["driver"] = f[1]
    mac, mrc, _ = run(["nmcli", "-g", "general.hwaddr", "dev", "show", WIFI_IFACE], timeout=15)
    if mrc == 0 and mac.strip():
        info["hwaddr"] = mac.strip().replace("\\:", ":")
    return info

def radio_state():
    out, rc, _ = run(["nmcli", "radio", "wifi"], timeout=15)
    if rc != 0:
        return ""
    s = out.strip().lower()
    return s if s in ("enabled", "disabled") else ""

def regulatory_domain():
    out, rc, _ = run(["iw", "reg", "get"], timeout=15)
    if rc == 0:
        for line in out.splitlines():
            s = line.strip()
            if s.startswith("country"):
                return s
    return ""

def link_info():
    info = {"connected": False, "ssid": "", "freq": "", "signal": "", "rate": ""}
    out, rc, _ = run(["iw", "dev", WIFI_IFACE, "link"], timeout=15)
    if rc != 0 or not out:
        return info
    for line in out.splitlines():
        s = line.strip()
        if s.startswith("Connected to"):
            info["connected"] = True
        elif s.startswith("SSID:"):
            info["ssid"] = s.split(":", 1)[1].strip()
        elif s.startswith("freq:"):
            info["freq"] = s.split(":", 1)[1].strip()
        elif s.startswith("signal:"):
            info["signal"] = s.split(":", 1)[1].strip()
        elif s.startswith("tx bitrate:"):
            info["rate"] = s.split(":", 1)[1].strip()
    return info

def band_channel_from_freq(freq_text):
    try:
        f = int(float((freq_text or "").split()[0]))
    except (ValueError, IndexError):
        return "", ""
    if f == 2484:
        return "2.4 GHz", "14"
    if 2400 <= f < 2500:
        return "2.4 GHz", str((f - 2407) // 5)
    if 4900 <= f < 5900:
        return "5 GHz", str((f - 5000) // 5)
    if 5925 <= f < 7125:
        return "6 GHz", str((f - 5950) // 5)
    return "", ""

def active_wifi_connection():
    out, rc, _ = run(["nmcli", "-t", "-f", "NAME,TYPE,DEVICE", "con", "show", "--active"],
                     timeout=15)
    if rc != 0:
        return ""
    for line in out.splitlines():
        f = _nm_split(line)
        if len(f) >= 3 and f[1] == WIFI_TYPE and f[2] == WIFI_IFACE:
            return f[0]
    return ""

def active_ap_info():
    out, rc, _ = run(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,CHAN,FREQ,RATE,SECURITY",
                      "dev", "wifi", "list", "--rescan", "no"], timeout=15)
    if rc != 0:
        return {}
    for line in out.splitlines():
        f = _nm_split(line)
        if len(f) >= 7 and f[0] == "*":
            return {"ssid": f[1], "signal": f[2], "chan": f[3], "freq": f[4],
                    "rate": f[5], "security": f[6]}
    return {}

def con_fields(name, fields):
    out, rc, _ = run(["nmcli", "-t", "-f", ",".join(fields), "con", "show", name],
                     timeout=15)
    if rc != 0:
        return {}
    res = {}
    for line in out.splitlines():
        f = _nm_split(line)
        if len(f) >= 2:
            res[f[0].split("[", 1)[0]] = f[1]
    return res

def con_value(name, field, sudo=False):
    cmd = (["sudo", "-n"] if sudo else []) + ["nmcli", "-g", field, "con", "show", name]
    out, rc, _ = run(cmd, timeout=15)
    return out.strip() if rc == 0 else ""

def ip4_info():
    info = {"address": [], "gateway": [], "dns": []}
    out, rc, _ = run(["nmcli", "-t", "-f", "IP4.ADDRESS,IP4.GATEWAY,IP4.DNS",
                      "dev", "show", WIFI_IFACE], timeout=15)
    if rc != 0:
        return {"address": "", "gateway": "", "dns": ""}
    for line in out.splitlines():
        f = _nm_split(line)
        if len(f) < 2 or not f[1]:
            continue
        key = f[0].split("[", 1)[0]
        if key == "IP4.ADDRESS":
            info["address"].append(f[1])
        elif key == "IP4.GATEWAY":
            info["gateway"].append(f[1])
        elif key == "IP4.DNS":
            info["dns"].append(f[1])
    return {k: ", ".join(v) for k, v in info.items()}

def saved_profile_rows():
    out, rc, err = run(["nmcli", "-t", "-f", ",".join(SAVED_FIELDS), "con", "show"],
                       timeout=20)
    rows = []
    if rc == 0:
        for line in out.splitlines():
            f = _nm_split(line)
            if len(f) < len(SAVED_FIELDS):
                f += [""] * (len(SAVED_FIELDS) - len(f))
            if f[1] != WIFI_TYPE:
                continue
            rows.append({"name": f[0], "autoconnect": f[2], "ssid": f[3],
                         "band": f[4], "mode": f[5], "security": f[6],
                         "priority": f[7]})
        return rows, ""
    for name in saved_connections():
        d = con_fields(name, ["connection.autoconnect", "802-11-wireless.ssid",
                              "802-11-wireless.band", "802-11-wireless.mode",
                              "802-11-wireless-security.key-mgmt",
                              "connection.autoconnect-priority"])
        rows.append({"name": name,
                     "autoconnect": d.get("connection.autoconnect", ""),
                     "ssid": d.get("802-11-wireless.ssid", ""),
                     "band": d.get("802-11-wireless.band", ""),
                     "mode": d.get("802-11-wireless.mode", ""),
                     "security": d.get("802-11-wireless-security.key-mgmt", ""),
                     "priority": d.get("connection.autoconnect-priority", "")})
    if rows:
        return rows, ""
    return rows, (err or out or "nmcli failed")

def status():
    def row(label, value):
        return "  %-25s : %s" % (label, value)

    dev = device_info()
    radio = radio_state()
    link = link_info()
    ip4 = ip4_info()
    active = active_wifi_connection()
    reg = regulatory_domain()
    if not reg and active:
        reg = con_value(active, WIFI_TYPE + ".regulatory-domain")

    lines = ["OpenStick Wi-Fi Manager", "=" * 78, "",
             "=== Interface: %s ===" % WIFI_IFACE,
             row("Device state / connection", "%s  |  %s" % (
                 _val(dev["state"], "unavailable"), _val(dev["connection"], "-"))),
             row("Driver", _val(dev["driver"])),
             row("MAC address", _val(dev["hwaddr"])),
             row("Wi-Fi radio", _val(radio, "unknown")),
             row("Regulatory domain", _val(reg)),
             ""]

    lines.append("=== Active Connection ===")
    prof = con_fields(active, ACTIVE_FIELDS) if active else {}
    ap = active_ap_info()
    if active or link.get("connected") or ap:
        ssid = link.get("ssid") or prof.get("802-11-wireless.ssid", "") or ap.get("ssid", "")
        mode = prof.get("802-11-wireless.mode", "")
        pband = prof.get("802-11-wireless.band", "")
        pchan = prof.get("802-11-wireless.channel", "")
        keymgmt = prof.get("802-11-wireless-security.key-mgmt", "") or ap.get("security", "")
        freq = link.get("freq", "") or ap.get("freq", "")
        band, chan = band_channel_from_freq(freq)
        if not band and pband:
            band = _band_name(pband)
        if not chan and pchan and pchan != "0":
            chan = pchan
        if not chan:
            chan = ap.get("chan", "")
        freq_txt = freq
        if freq_txt and freq_txt.replace(".", "", 1).isdigit():
            freq_txt += " MHz"
        sig_txt = link.get("signal", "")
        if sig_txt.lower().endswith("dbm"):
            try:
                pct = max(0, min(100, 2 * (int(float(sig_txt.split()[0])) + 100)))
                sig_txt = "%s (%d%%)" % (sig_txt, pct)
            except (ValueError, IndexError):
                pass
        if not sig_txt and ap.get("signal"):
            sig_txt = ap["signal"] + "%"
        rate = link.get("rate", "") or ap.get("rate", "")
        lines.append(row("Profile", _val(active, "(none)")))
        lines.append(row("UUID", _val(prof.get("connection.uuid", ""))))
        lines.append(row("SSID", _val(ssid)))
        lines.append(row("Mode", _val(mode)))
        lines.append(row("Band", _val(band)))
        lines.append(row("Channel", _val(chan)))
        lines.append(row("Frequency", _val(freq_txt)))
        lines.append(row("Rate", _val(rate)))
        lines.append(row("Signal", _val(sig_txt)))
        lines.append(row("Security", _val(keymgmt, "open")))
        lines.append(row("IPv4 address", _val(ip4["address"])))
        lines.append(row("Gateway", _val(ip4["gateway"])))
        lines.append(row("DNS", _val(ip4["dns"])))
        lines.append(row("Autoconnect", _val(prof.get("connection.autoconnect", ""))))
    else:
        lines.append("  Not connected - use 'Join Network' or 'Saved Profiles'.")
    lines.append("")

    lines.append("=== Available Networks (scan) ===")
    nets = scan()
    if not nets:
        lines.append("  No networks found - move closer to an AP or try Refresh.")
        if radio == "disabled":
            lines.append("  Wi-Fi radio is OFF - use 'Radio Toggle' to turn it on.")
    else:
        lines.append("  %-28s %4s %-7s %s" % ("SSID", "SIG", "BARS", "SECURITY"))
        for ssid, (sig, sec, cur) in nets:
            bars = "#" * max(1, min(5, sig // 20))
            lines.append("  %-28s %3d%% %-7s %s%s" % (ssid[:28], sig, bars,
                         sec if sec else "OPEN", "  [ACTIVE]" if cur else ""))
    lines.append("")

    lines.append("=== Saved Wi-Fi Profiles ===")
    rows, perr = saved_profile_rows()
    if perr:
        lines.append("  Unable to read saved profiles: %s" % perr[-200:])
    elif not rows:
        lines.append("  (no saved Wi-Fi profiles)")
    else:
        lines.append("  %-22s %-24s %-5s %-5s %-11s %s" % (
            "NAME", "SSID", "AUTO", "PRIO", "SECURITY", "BAND / MODE"))
        for r in rows:
            bm = "%s / %s" % (_band_name(r["band"]), r["mode"] or "-")
            lines.append("  %-22s %-24s %-5s %-5s %-11s %s" % (
                _clip(r["name"], 22), _clip(r["ssid"] or "-", 24),
                r["autoconnect"] or "-", r["priority"] or "-",
                _clip(r["security"] or "open", 11), _clip(bm, 30)))
    lines.append("")
    return "\n".join(lines) + "\n", nets

def saved_connections():
    out, _, _ = run(["nmcli", "-t", "-f", "NAME,TYPE,AUTOCONNECT", "con", "show"])
    names = []
    for line in out.splitlines():
        f = _nm_split(line)
        if len(f) >= 2 and f[0] and f[1] == "802-11-wireless":
            names.append(f[0])
    return names

def wifi_profile_for_ssid(ssid):
    out, rc, _ = run(["sudo", "-n", "nmcli", "-t", "-f", "NAME,TYPE", "con", "show"])
    if rc != 0:
        return None
    best = None
    for line in out.splitlines():
        f = _nm_split(line)
        if len(f) < 2 or not f[0] or f[1] != "802-11-wireless":
            continue
        name = f[0]
        cur, qrc, _ = run(["sudo", "-n", "nmcli", "-g", "802-11-wireless.ssid",
                           "con", "show", name])
        if qrc != 0 or cur != ssid:
            continue
        mode, mrc, _ = run(["sudo", "-n", "nmcli", "-g", "802-11-wireless.mode",
                            "con", "show", name])
        if mrc == 0 and mode == "ap":
            continue
        prio_s, prc, _ = run(["sudo", "-n", "nmcli", "-g",
                              "connection.autoconnect-priority", "con", "show", name])
        try:
            prio = int(prio_s) if prc == 0 else 0
        except ValueError:
            prio = 0
        if best is None or prio > best[1]:
            best = (name, prio)
    return best[0] if best else None

def nmcli_quote(value):
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'

def join(nets):
    if not nets:
        message("No networks available. Try Refresh."); return
    combo = "!".join(s for s, _ in nets)
    p = yad("--form", "--title=Join Wi-Fi Network", "--width=420",
            "--always-print-result",
            "--field=Network:CB", combo, "--button=Join:0", "--button=Cancel:1")
    if p.returncode != 0: return
    ssid = p.stdout.strip().split("|")[0].strip()
    if not ssid: return
    existing = wifi_profile_for_ssid(ssid)
    if existing:
        _, mod_rc, _ = run(["sudo", "-n", "nmcli", "con", "modify", existing,
                            "connection.autoconnect", "yes"])
        act, arc, _ = run(["sudo", "-n", "nmcli", "-t", "-f", "NAME,DEVICE",
                           "con", "show", "--active"])
        already = False
        if arc == 0:
            for line in act.splitlines():
                parts = _nm_split(line)
                if len(parts) == 2 and parts[0] == existing and parts[1] == "wlan0":
                    already = True
        if already:
            if mod_rc != 0:
                message("Already connected to '%s' using '%s', but enabling autoconnect "
                        "failed (exit %d)." % (ssid, existing, mod_rc))
            else:
                message("Already connected to '%s' using saved profile '%s'.\n"
                        "No password needed." % (ssid, existing))
            return
        out, rc, err = run(["sudo", "-n", "nmcli", "con", "up", existing], timeout=60)
        if rc == 0:
            if mod_rc != 0:
                message("Connected to '%s' using saved profile '%s', but enabling "
                        "autoconnect failed (exit %d)." % (ssid, existing, mod_rc))
            else:
                message("Connected to '%s' using saved profile '%s'.\n"
                        "No password needed." % (ssid, existing))
        else:
            details = (err or out or "nmcli failed")[-500:]
            message("Could not activate saved profile '%s' for '%s' (exit %d).\n%s"
                    % (existing, ssid, rc, details))
        return
    sec = dict(nets).get(ssid, ("", "", False))[1]
    password = ""
    secured = bool(sec and sec != "--")
    if secured:
        q = yad("--entry", "--title=Wi-Fi Password", "--no-markup",
                "--text=Password for '%s':" % ssid, "--entry-label=Password",
                "--hide-text", "--button=Join:0", "--button=Cancel:1")
        if q.returncode != 0: return
        password = q.stdout.rstrip("\n")
        if not password:
            message("No password entered for '%s'." % ssid)
            return
    name = "wifi-" + ssid
    add = ["sudo", "-n", "nmcli", "con", "add", "type", "wifi",
           "con-name", name, "ifname", "wlan0", "ssid", ssid,
           "connection.autoconnect", "yes",
           "connection.autoconnect-priority", "30"]
    out, rc, err = run(add, timeout=30)
    if rc != 0:
        details = (err or out or "nmcli failed")[-500:]
        message("Join '%s' FAILED: could not save profile '%s' (exit %d).\n%s"
                % (ssid, name, rc, details))
        return
    if secured:
        script = ("set 802-11-wireless-security.key-mgmt wpa-psk\n"
                  "set 802-11-wireless-security.psk %s\n"
                  "save\nquit\n" % nmcli_quote(password))
        _, erc, _ = run(["sudo", "-n", "nmcli", "con", "edit", name],
                        timeout=30, input_text=script)
        chk, crc, _ = run(["sudo", "-n", "nmcli", "-s", "-g",
                           "802-11-wireless-security.psk", "con", "show", name])
        if erc != 0 or crc != 0 or not chk or chk == "--":
            run(["sudo", "-n", "nmcli", "con", "delete", name], timeout=20)
            message("Join '%s' FAILED: could not save the password for '%s' "
                    "(edit exit %d, verify exit %d)." % (ssid, name, erc, crc))
            return
    out, rc, err = run(["sudo", "-n", "nmcli", "con", "up", name], timeout=60)
    if rc == 0:
        message("Joined '%s' and saved profile '%s' with autoconnect enabled." % (ssid, name))
    else:
        details = (err or out or "nmcli failed")[-500:]
        message("Saved profile '%s' for '%s', but connecting failed (exit %d).\n%s"
                % (name, ssid, rc, details))

def manage_saved():
    names = saved_connections()
    if not names:
        message("No saved Wi-Fi profiles."); return
    p = yad("--form", "--title=Saved Wi-Fi Networks", "--width=400",
            "--always-print-result",
            "--field=Profile:CB", "!".join(names),
            "--button=Activate:2", "--button=Forget:3", "--button=Cancel:1")
    if p.returncode not in (2, 3): return
    name = p.stdout.strip().split("|")[0].strip()
    if not name or name not in names:
        message("'%s' is not a saved Wi-Fi profile - nothing changed." % name)
        return
    if p.returncode == 2:
        out, rc, err = run(["sudo", "-n", "nmcli", "con", "up", name], timeout=45)
        message("Activate '%s': %s\n%s" % (
            name, "OK" if rc == 0 else "FAILED",
            out[-400:] if rc == 0 else (err or out or "nmcli failed")[-400:]))
    else:
        confirm = yad("--question", "--title=Forget Wi-Fi Profile", "--no-markup",
                      "--width=440",
                      "--text=Forget saved Wi-Fi profile '%s'?\n"
                              "Its saved password will be removed." % name,
                      "--button=Cancel:1", "--button=Forget:0")
        if confirm.returncode != 0:
            return
        out, rc, err = run(["sudo", "-n", "nmcli", "con", "delete", name], timeout=20)
        message("Forget '%s': %s" % (
            name, "OK" if rc == 0 else (err or out or "nmcli failed")[-300:]))

def disconnect_wlan0():
    out, rc, err = run(["sudo", "-n", "nmcli", "dev", "disconnect", WIFI_IFACE],
                       timeout=20)
    if rc == 0:
        message("Disconnected %s (exit %d)" % (WIFI_IFACE, rc))
    else:
        details = (err or out or "nmcli failed")[-400:]
        message("Disconnect %s FAILED (exit %d).\n%s" % (WIFI_IFACE, rc, details))

def radio_toggle():
    cur = radio_state()
    if cur not in ("enabled", "disabled"):
        message("Could not determine Wi-Fi radio state (nmcli radio wifi failed).")
        return
    target = "off" if cur == "enabled" else "on"
    out, rc, err = run(["sudo", "-n", "nmcli", "radio", "wifi", target], timeout=20)
    now = radio_state() or "unknown"
    if rc == 0:
        message("Wi-Fi radio is now %s." % now)
    else:
        details = (err or out or "nmcli failed")[-400:]
        message("Wi-Fi radio toggle to %s FAILED (exit %d).\n%s" % (target, rc, details))

def pick_wifi_profile(title):
    names = saved_connections()
    if not names:
        message("No saved Wi-Fi profiles.")
        return None
    p = yad("--form", "--title=" + title, "--width=420",
            "--always-print-result",
            "--field=Profile:CB", "!".join(names),
            "--button=Select:0", "--button=Cancel:1")
    if p.returncode != 0:
        return None
    name = p.stdout.strip().split("|")[0].strip()
    if not name:
        return None
    if name not in names:
        message("'%s' is not a saved Wi-Fi profile - nothing changed." % name)
        return None
    return name

def toggle_autoconnect():
    name = pick_wifi_profile("Autoconnect - Wi-Fi Profile")
    if not name:
        return
    cur = con_value(name, "connection.autoconnect", sudo=True).lower()
    if cur not in ("yes", "no"):
        message("Could not read autoconnect state for '%s'." % name)
        return
    target = "no" if cur == "yes" else "yes"
    out, rc, err = run(["sudo", "-n", "nmcli", "con", "modify", name,
                        "connection.autoconnect", target], timeout=20)
    if rc == 0:
        message("Profile '%s': autoconnect %s -> %s." % (name, cur, target))
    else:
        details = (err or out or "nmcli failed")[-400:]
        message("Could not change autoconnect for '%s' (exit %d).\n%s"
                % (name, rc, details))

def set_priority():
    name = pick_wifi_profile("Priority - Wi-Fi Profile")
    if not name:
        return
    cur = con_value(name, "connection.autoconnect-priority", sudo=True)
    q = yad("--entry", "--title=Autoconnect Priority", "--no-markup",
            "--text=Autoconnect priority for Wi-Fi profile '%s'\n"
                    "(integer; higher = preferred, 0 = default):" % name,
            "--entry-label=Priority", "--entry-text=" + (cur if cur else "0"),
            "--width=460", "--button=OK:0", "--button=Cancel:1")
    if q.returncode != 0:
        return
    raw = q.stdout.strip()
    try:
        prio = int(raw)
    except ValueError:
        message("Invalid priority '%s' for '%s'.\n"
                "Enter a whole number (for example 0, 10, 30)." % (raw, name))
        return
    out, rc, err = run(["sudo", "-n", "nmcli", "con", "modify", name,
                        "connection.autoconnect-priority", str(prio)], timeout=20)
    if rc == 0:
        message("Profile '%s': autoconnect priority set to %d." % (name, prio))
    else:
        details = (err or out or "nmcli failed")[-400:]
        message("Could not set priority for '%s' (exit %d).\n%s"
                % (name, rc, details))

def advanced_editor():
    try:
        subprocess.Popen(["nm-connection-editor"], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    except Exception as e:
        message("Could not start nm-connection-editor:\n%s" % e)

def main():
    while True:
        try:
            text, nets = status()
        except Exception as e:
            text, nets = "Wi-Fi status error: %s\n" % e, []
        try:
            with open(STATUS_FILE, "w", encoding="utf-8") as f:
                f.write(text)
        except Exception as e:
            message("Could not write status file %s:\n%s" % (STATUS_FILE, e))
            return
        height = max(300, min(640, 48 + 15 * len(text.splitlines())))
        p = yad("--text-info", "--title=Wi-Fi Manager (OpenStick)",
                "--fontname=Monospace 9",
                "--width=1260", "--height=%d" % height, "--buttons-layout=center",
                "--filename=" + STATUS_FILE,
                "--button=Join Network:2", "--button=Saved Profiles:3",
                "--button=Disconnect:4", "--button=Radio Toggle:5",
                "--button=Autoconnect:6", "--button=Priority:7",
                "--button=Refresh:8", "--button=Advanced Editor:9",
                "--button=Close:0")
        rc = p.returncode
        if rc in (0, 1, 252): return
        try:
            if rc == 2: join(nets)
            elif rc == 3: manage_saved()
            elif rc == 4: disconnect_wlan0()
            elif rc == 5: radio_toggle()
            elif rc == 6: toggle_autoconnect()
            elif rc == 7: set_priority()
            elif rc == 9: advanced_editor()
            # rc == 8 is Refresh: loop and rebuild status
        except Exception as e:
            message("Wi-Fi Manager error:\n%s" % e)

if __name__ == "__main__":
    main()
