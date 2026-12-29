#!/usr/bin/env python3
"""Bluetooth Manager for OpenStick - BlueZ + BlueALSA via yad (Bluetooth only)."""
import math, os, re, shutil, struct, subprocess, tempfile, wave

os.environ.setdefault("DISPLAY", ":1")

DEV_RE = r"([0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5})"

AUDIO_UUIDS = {
    "1108": "Headset",
    "110a": "A2DP Source",
    "110b": "A2DP Sink",
    "110c": "AVRCP Target",
    "110d": "AVDTP",
    "110e": "AVRCP Controller",
    "1112": "Headset AG",
    "111e": "Handsfree",
    "111f": "Handsfree AG",
}

BT_SERVICES = ["bluetooth", "bluealsa", "bluealsa-aplay",
               "openstick-bt-setup", "openstick-bt-agent"]

def run(cmd, timeout=12):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout, text=True, errors="replace")
        out = re.sub(r"\x1b\[[0-9;]*[mK]", "", p.stdout)
        if p.returncode != 0 and p.stderr:
            err = re.sub(r"\x1b\[[0-9;]*[mK]", "", p.stderr).strip()
            if err:
                out = (out.rstrip() + "\n" + err).strip() if out.strip() else err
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

def message(msg, title="Bluetooth Manager", kind="info"):
    icon = "--image=dialog-error" if kind == "error" else "--image=dialog-information"
    run(["yad", "--info", "--no-markup", "--title=" + title, "--width=480", icon,
         "--text=" + msg, "--button=OK:0"], timeout=300)

def timeout_seconds(raw):
    s = str(raw or "")
    m = re.search(r"\((\d+)\)", s)
    if m:
        return int(m.group(1))
    m = re.fullmatch(r"\s*(\d+)\s*", s)
    if m:
        return int(m.group(1))
    return None

def _fmt_timeout(raw):
    n = timeout_seconds(raw)
    if n is None:
        return (str(raw).strip() if raw is not None else "") or "n/a"
    if n == 0:
        return "always"
    return "%d s" % n

def parse_info(text):
    d = {}
    for line in text.splitlines():
        m = re.match(r"^\s+([A-Za-z][A-Za-z ]*?):\s*(.*)$", line)
        if m:
            k = m.group(1).strip()
            if k not in d:
                d[k] = m.group(2).strip()
    return d

def key_uuids(info):
    found = []
    for line in info.splitlines():
        s = line.strip()
        if not s.upper().startswith("UUID:"):
            continue
        m = re.search(r"([0-9a-fA-F]{8})-[0-9a-fA-F]{4}-", s)
        if not m:
            continue
        # bluetoothctl prints full 128-bit UUIDs (e.g. 0000110b-0000-...);
        # AUDIO_UUIDS keys are the short 4-hex form (110b), so strip the
        # leading zeros before the lookup.
        h = m.group(1).lower().lstrip("0")
        label = AUDIO_UUIDS.get(h)
        if label and label not in found:
            found.append(label)
    return found

def parse_device_lines(text):
    devs = []
    seen = set()
    for line in text.splitlines():
        m = re.match(r"^\s*(?:\[NEW\]\s+)?Device\s+" + DEV_RE + r"\s*(.*)$", line)
        if not m:
            continue
        mac = m.group(1).upper()
        if mac in seen:
            continue
        seen.add(mac)
        name = m.group(2).strip() or "(unknown)"
        devs.append((mac, name))
    return devs

def paired_devices():
    out, rc = run(["bluetoothctl", "devices", "Paired"], timeout=10)
    return parse_device_lines(out)

def device_info(mac):
    info, irc = run(["bluetoothctl", "info", mac], timeout=10)
    return (parse_info(info) if irc == 0 else {}), info if irc == 0 else ""

def a2dp_candidates():
    cands = []
    for mac, name in paired_devices():
        d, info = device_info(mac)
        if not d:
            continue
        if d.get("Name"):
            name = d["Name"]
        services = key_uuids(info)
        connected = d.get("Connected") == "yes"
        sink = "A2DP Sink" in services
        if not (connected or sink):
            continue
        tags = []
        if connected:
            tags.append("connected")
        if sink:
            tags.append("A2DP Sink")
        cands.append((0 if connected else 1, mac, name + " [" + ", ".join(tags) + "]"))
    cands.sort(key=lambda c: (c[0], c[2].lower()))
    return [(mac, label) for _, mac, label in cands]

def service_states():
    states = {}
    for unit in BT_SERVICES:
        out, rc = run(["systemctl", "is-active", unit], timeout=8)
        states[unit] = out.strip() if rc == 0 else "inactive"
    return states

def status_text():
    lines = []
    lines.append("=== BLUETOOTH CONTROLLER ===")
    show, show_rc = run(["bluetoothctl", "show"], timeout=10)
    if show_rc != 0 or "Controller" not in show:
        lines.append("  bluetoothctl unavailable or no controller (exit %d)" % show_rc)
        for l in show.strip().splitlines()[:3]:
            lines.append("  " + l[:120])
    else:
        d = parse_info(show)
        m = re.search(r"Controller\s+" + DEV_RE, show)
        ctl_mac = m.group(1).upper() if m else "n/a"
        lines.append("Alias:            %s" % (d.get("Alias") or d.get("Name") or "n/a"))
        lines.append("Address:          %s" % (d.get("Address") or ctl_mac))
        lines.append("Class:            %s" % d.get("Class", "n/a"))
        lines.append("Powered:          %s" % d.get("Powered", "n/a"))
        hci, hrc = run(["hciconfig", "hci0"], timeout=8)
        conn_state = "yes" if hrc == 0 and "UP RUNNING" in hci else "no"
        lines.append("Connectable:      %s" % conn_state)
        lines.append("Discoverable:     %s (timeout: %s)" % (
            d.get("Discoverable", "n/a"),
            _fmt_timeout(d.get("DiscoverableTimeout", ""))))
        lines.append("Pairable:         %s (timeout: %s)" % (
            d.get("Pairable", "n/a"),
            _fmt_timeout(d.get("PairableTimeout", ""))))
        lines.append("Modalias:         %s" % d.get("Modalias", "n/a"))
        roles = [l.split(":", 1)[1].strip() for l in show.splitlines() if l.strip().startswith("Roles:")]
        if roles:
            lines.append("Roles:            %s" % ", ".join(roles))
    ver, vrc = run(["bluetoothctl", "--version"], timeout=8)
    ver_line = ver.strip().splitlines()[-1].strip() if vrc == 0 and ver.strip() else "n/a"
    lines.append("BlueZ:            %s" % ver_line)
    lines.append("")
    paired = paired_devices()
    lines.append("=== PAIRED DEVICES (%d) ===" % len(paired))
    if not paired:
        lines.append("  (none - use 'Scan/Pair' to add a device)")
    for mac, name in paired:
        d, info = device_info(mac)
        if d.get("Name"):
            name = d["Name"]
        lines.append("- %s  %s" % (mac, name))
        lines.append("    Alias: %s  Paired: %s  Trusted: %s  Connected: %s  Blocked: %s" % (
            d.get("Alias", "n/a"), d.get("Paired", "n/a"), d.get("Trusted", "n/a"),
            d.get("Connected", "n/a"), d.get("Blocked", "n/a")))
        services = key_uuids(info)
        lines.append("    Services: %s" % (", ".join(services) if services else "(none/unknown)"))
        if d.get("RSSI"):
            lines.append("    RSSI: %s" % d["RSSI"])
    lines.append("")
    lines.append("=== BLUEALSA AUDIO ===")
    if not shutil.which("bluealsa-aplay"):
        lines.append("  bluealsa-aplay not installed")
    else:
        pcm, prc = run(["sudo", "-n", "bluealsa-aplay", "-L"], timeout=10)
        if prc != 0:
            first = pcm.strip().splitlines()[0][:100] if pcm.strip() else "no output"
            lines.append("  PCMs unavailable (exit %d): %s" % (prc, first))
        else:
            pl = [l.strip() for l in pcm.splitlines() if l.strip()]
            if pl:
                for l in pl[:6]:
                    lines.append("  " + l)
                if len(pl) > 6:
                    lines.append("  ... (+%d more)" % (len(pl) - 6))
            else:
                lines.append("  (no PCMs - connect a paired A2DP device)")
    lines.append("aplay:            %s" % ("installed" if shutil.which("aplay") else "not installed"))
    lines.append("")
    lines.append("=== BLUETOOTH SERVICES ===")
    for unit, state in service_states().items():
        lines.append("  %-22s %s" % (unit + ":", state))
    return "\n".join(lines) + "\n"

def pick_device(title, devices):
    if not devices:
        return None
    items = []
    for mac, label in devices:
        clean = re.sub(r"\s+", " ", re.sub(r"[!|]", " ", str(label))).strip() or "(unknown)"
        items.append("%s  %s" % (mac, clean))
    out, rc, _ = yad(["--form", "--title=" + title, "--width=560",
                      "--field=Device:CB", "!".join(items),
                      "--button=Select:0", "--button=Cancel:1"])
    if rc != 0:
        return None
    m = re.search(DEV_RE, out)
    if not m:
        return None
    mac = m.group(1).upper()
    for dmac, label in devices:
        if dmac.upper() == mac:
            return dmac, label
    return mac, "(unknown)"

def choose_paired(title):
    devs = paired_devices()
    if not devs:
        message("No paired Bluetooth devices.\nUse 'Scan/Pair' first.", title=title, kind="error")
        return None
    items = []
    for mac, name in devs:
        d, _ = device_info(mac)
        if d.get("Name"):
            name = d["Name"]
        tags = []
        if d.get("Connected") == "yes":
            tags.append("connected")
        if d.get("Trusted") == "yes":
            tags.append("trusted")
        items.append((mac, name + ((" [" + ", ".join(tags) + "]") if tags else "")))
    return pick_device(title, items)

def do_power(on):
    out, rc = run(["bluetoothctl", "power", "on" if on else "off"], timeout=15)
    ok = rc == 0 and "Failed" not in out
    message("Power %s: %s\n%s" % ("On" if on else "Off", "OK" if ok else "FAILED (exit %d)" % rc,
                                  out.strip()[-400:] or "(no output)"),
            title="Power " + ("On" if on else "Off"), kind="info" if ok else "error")

def do_discoverable():
    show, _ = run(["bluetoothctl", "show"], timeout=10)
    d = parse_info(show)
    disc = timeout_seconds(d.get("DiscoverableTimeout", ""))
    pair = timeout_seconds(d.get("PairableTimeout", ""))
    out, rc, _ = yad(["--form", "--title=Pair / Discoverable", "--width=460",
                      # yad 0.40 has no inline default-value syntax; defaults
                      # are passed as positional args in field order.
                      "--field=Discoverable timeout, seconds (0=always)",
                      "--field=Pairable timeout, seconds (0=always)",
                      "--button=Apply:0", "--button=Cancel:1",
                      str(180 if disc is None else disc),
                      str(0 if pair is None else pair)])
    if rc != 0:
        return
    fields = [f.strip() for f in out.split("|")]
    logs = []
    ok = True
    for label, val in zip(("discoverable-timeout", "pairable-timeout"), fields):
        if re.fullmatch(r"\d+", val):
            o, r = run(["bluetoothctl", label, val], timeout=10)
            good = r == 0 and "Failed" not in o
            ok = ok and good
            logs.append("%s %s (exit %d): %s" % (label, val, r, o.strip()[-160:] or "(no output)"))
        elif val:
            logs.append("%s not changed (invalid value '%s')" % (label, val[:40]))
    for cmd in (["pairable", "on"], ["discoverable", "on"]):
        o, r = run(["bluetoothctl"] + cmd, timeout=10)
        good = r == 0 and "Failed" not in o
        ok = ok and good
        logs.append("%s (exit %d): %s" % (" ".join(cmd), r, o.strip()[-160:] or "(no output)"))
    message("Pair / Discoverable: %s\n\n%s" % ("OK" if ok else "finished with errors", "\n".join(logs)),
            title="Pair / Discoverable", kind="info" if ok else "error")

def do_scan_pair():
    out, scan_rc = run(["bluetoothctl", "--timeout=8", "scan", "on"], timeout=25)
    found = {}
    for mac, name in parse_device_lines(out):
        if mac not in found or (found[mac] == "(unknown)" and name != "(unknown)"):
            found[mac] = name
    paired = paired_devices()
    paired_macs = {m.upper() for m, _ in paired}
    for mac, name in paired:
        if mac not in found:
            found[mac] = name
    if not found:
        detail = out.strip()[-200:]
        message("No Bluetooth devices discovered during the 8 second scan.\n"
                "Make sure the device is powered on and in pairing mode, then try again."
                + (("\n\nScan output:\n" + detail) if detail else ""),
                title="Scan/Pair", kind="error")
        return
    devices = []
    for mac in sorted(found, key=lambda m: (found[m] == "(unknown)", found[m].lower(), m)):
        name = found[mac]
        tags = []
        if mac in paired_macs:
            tags.append("paired")
            d, _ = device_info(mac)
            if d.get("Name"):
                name = d["Name"]
            if d.get("Connected") == "yes":
                tags.append("connected")
        devices.append((mac, name + ((" [" + ", ".join(tags) + "]") if tags else "")))
    chosen = pick_device("Scan/Pair", devices)
    if not chosen:
        return
    mac, label = chosen
    logs = []
    all_ok = True
    for args, timeout in ((["pair", mac], 25), (["trust", mac], 12), (["connect", mac], 20)):
        o, r = run(["bluetoothctl"] + args, timeout=timeout)
        ok = (r == 0 and "Failed" not in o) or "AlreadyExists" in o
        all_ok = all_ok and ok
        logs.append("%s: %s\n  %s" % (args[0], "OK" if ok else "FAILED (exit %d)" % r,
                                      o.strip()[-300:] or "(no output)"))
    message("Device: %s  %s\n\n%s" % (mac, label, "\n".join(logs)),
            title="Scan/Pair", kind="info" if all_ok else "error")

def do_connect():
    chosen = choose_paired("Connect Bluetooth Device")
    if not chosen:
        return
    mac, label = chosen
    out, rc = run(["bluetoothctl", "connect", mac], timeout=20)
    ok = rc == 0 and "Failed" not in out
    message("Connect %s\n%s: %s\n%s" % (label, mac, "OK" if ok else "FAILED (exit %d)" % rc,
                                        out.strip()[-400:] or "(no output)"),
            title="Connect", kind="info" if ok else "error")

def do_disconnect():
    chosen = choose_paired("Disconnect Bluetooth Device")
    if not chosen:
        return
    mac, label = chosen
    out, rc = run(["bluetoothctl", "disconnect", mac], timeout=15)
    ok = rc == 0 and "Failed" not in out
    message("Disconnect %s\n%s: %s\n%s" % (label, mac, "OK" if ok else "FAILED (exit %d)" % rc,
                                           out.strip()[-400:] or "(no output)"),
            title="Disconnect", kind="info" if ok else "error")

def do_remove():
    chosen = choose_paired("Remove Bluetooth Device")
    if not chosen:
        return
    mac, label = chosen
    _, crc, _ = yad(["--question", "--title=Remove Bluetooth Device", "--no-markup",
                     "--width=440",
                     "--text=Remove paired device %s (%s)?\n"
                             "It will need to be paired again." % (label, mac),
                     "--button=Cancel:1", "--button=Remove:0"])
    if crc != 0:
        return
    out, rc = run(["bluetoothctl", "remove", mac], timeout=15)
    ok = rc == 0 and "Failed" not in out
    message("Remove %s\n%s: %s\n%s" % (label, mac, "OK" if ok else "FAILED (exit %d)" % rc,
                                       out.strip()[-400:] or "(no output)"),
            title="Remove", kind="info" if ok else "error")

def do_device_settings():
    chosen = choose_paired("Bluetooth Device Settings")
    if not chosen:
        return
    mac, label = chosen
    d, _ = device_info(mac)
    cur_alias = d.get("Alias", "")
    cur_trust = "yes" if d.get("Trusted") == "yes" else "no"
    cur_block = "yes" if d.get("Blocked") == "yes" else "no"
    # yad 0.40 fills fields from positional args in field order ("^item" in a
    # CB list preselects it). The previous inline "::value" / inline "CB(...)"
    # syntax is not supported by this yad: it mis-parsed the Alias field and
    # left Blocked with no choices.
    out, rc, _ = yad(["--form", "--title=Device Settings", "--no-markup", "--width=480",
                      "--text=" + label + "\n" + mac,
                      "--field=Alias",
                      "--field=Trusted:CB",
                      "--field=Blocked:CB",
                      "--button=Save:0", "--button=Cancel:1",
                      re.sub(r"[!|]", " ", cur_alias),
                      "^yes!no" if cur_trust == "yes" else "yes!^no",
                      "^yes!no" if cur_block == "yes" else "yes!^no"])
    if rc != 0:
        return
    fields = [f.strip() for f in out.split("|")]
    if len(fields) < 3:
        message("Unexpected form output.", title="Device Settings", kind="error")
        return
    new_alias, trust, block = fields[0], fields[1], fields[2]
    logs = []
    ok = True
    if new_alias and new_alias != cur_alias:
        o, r = run(["bluetoothctl", "set-alias", mac, new_alias], timeout=12)
        good = r == 0 and "Failed" not in o
        ok = ok and good
        logs.append("Alias -> '%s': %s\n  %s" % (new_alias, "OK" if good else "FAILED",
                                                  o.strip()[-200:] or "(no output)"))
    if trust != cur_trust:
        o, r = run(["bluetoothctl", "trust" if trust == "yes" else "untrust", mac], timeout=12)
        good = r == 0 and "Failed" not in o
        ok = ok and good
        logs.append("Trusted -> %s: %s\n  %s" % (trust, "OK" if good else "FAILED",
                                                  o.strip()[-200:] or "(no output)"))
    if block != cur_block:
        o, r = run(["bluetoothctl", "block" if block == "yes" else "unblock", mac], timeout=12)
        good = r == 0 and "Failed" not in o
        ok = ok and good
        logs.append("Blocked -> %s: %s\n  %s" % (block, "OK" if good else "FAILED",
                                                  o.strip()[-200:] or "(no output)"))
    if not logs:
        logs.append("No changes requested.")
    message("Device: %s  %s\n\n%s" % (label, mac, "\n".join(logs)),
            title="Device Settings", kind="info" if ok else "error")

def make_tone_wav(path, seconds=2.0, freq=440.0, rate=44100, amp=12000):
    n = int(seconds * rate)
    frames = bytearray()
    for i in range(n):
        v = int(amp * math.sin(2.0 * math.pi * freq * i / rate))
        frames += struct.pack("<h", v)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))

def do_test_tone():
    if not shutil.which("aplay"):
        message("Cannot play test tone: 'aplay' not found.\nInstall alsa-utils (e.g. sudo apt install alsa-utils).",
                title="Test Tone", kind="error")
        return
    cands = a2dp_candidates()
    if not cands:
        message("No connected or A2DP-capable paired Bluetooth device.\nPair and connect a headset/speaker first (Scan/Pair).",
                title="Test Tone", kind="error")
        return
    chosen = pick_device("Test Tone", cands)
    if not chosen:
        return
    mac, label = chosen
    path = None
    try:
        try:
            fd, path = tempfile.mkstemp(prefix="bt-tone-", suffix=".wav", dir="/tmp")
        except Exception:
            fd, path = tempfile.mkstemp(prefix="bt-tone-", suffix=".wav")
        os.close(fd)
        make_tone_wav(path)
        out, rc = run(["sudo", "-n", "aplay", "-D", "bluealsa:DEV=%s,PROFILE=a2dp" % mac, path], timeout=20)
    except Exception as e:
        message("Test tone failed: %s" % e, title="Test Tone", kind="error")
        return
    finally:
        if path:
            try: os.unlink(path)
            except OSError: pass
    ok = rc == 0
    message("2 s / 440 Hz test tone to %s\nDevice: %s\naplay: %s\n%s" % (
        label, mac, "OK" if ok else "FAILED (exit %d)" % rc, out.strip()[-400:] or "(no output)"),
        title="Test Tone", kind="info" if ok else "error")

def main():
    while True:
        text = status_text()
        height = max(300, min(640, 48 + 15 * len(text.splitlines())))
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write(text)
            path = f.name
        try:
            try:
                p = subprocess.run([
                    "yad", "--text-info", "--title=Bluetooth Manager",
                    "--fontname=Monospace 9", "--width=1260", "--height=%d" % height,
                    "--filename=" + path, "--buttons-layout=center",
                    "--button=Power On:2", "--button=Power Off:3",
                    "--button=Discover:4", "--button=Scan/Pair:5",
                    "--button=Connect:6", "--button=Disconnect:7",
                    "--button=Remove:8", "--button=Settings:11",
                    "--button=Tone:9", "--button=Refresh:10",
                    "--button=Close:0",
                ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                rc = p.returncode
            except Exception as e:
                message("Cannot start yad: %s" % e, kind="error")
                return
        finally:
            try: os.unlink(path)
            except OSError: pass
        if rc in (0, 1, 252):
            return
        try:
            if rc == 2:
                do_power(True)
            elif rc == 3:
                do_power(False)
            elif rc == 4:
                do_discoverable()
            elif rc == 5:
                do_scan_pair()
            elif rc == 6:
                do_connect()
            elif rc == 7:
                do_disconnect()
            elif rc == 8:
                do_remove()
            elif rc == 9:
                do_test_tone()
            elif rc == 10:
                continue
            elif rc == 11:
                do_device_settings()
        except Exception as e:
            message("Unexpected error: %s" % e, kind="error")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        message("Unexpected error: %s" % e, kind="error")