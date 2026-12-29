#!/usr/bin/env python3
"""LTE / SIM Manager for OpenStick - ModemManager + NetworkManager via yad."""
import os, re, subprocess, sys, tempfile, xml.etree.ElementTree as ET

os.environ.setdefault("DISPLAY", ":1")

MBPI_XML = os.environ.get("OPENSTICK_MBPI_XML", "/usr/share/mobile-broadband-provider-info/serviceproviders.xml")
BD_APN_FALLBACK = [
    ("47001", "Grameenphone", "gpinternet"),
    ("47002", "Robi", "internet"),
    ("47003", "Banglalink", "blweb"),
    ("47004", "Teletalk", "wap"),
    ("47007", "Airtel", "internet"),
]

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

def field(text, key):
    m = re.search(r"\|\s*" + re.escape(key) + r":\s*(.+)", text)
    return m.group(1).strip() if m else "n/a"

def field_any(text, keys):
    for key in keys:
        value = field(text, key)
        if value != "n/a":
            return value
    return "n/a"

def nmget(prop, con="lte"):
    out, rc = run(["nmcli", "-g", prop, "con", "show", con])
    return out.strip() if rc == 0 else "n/a"

def sudo_nm(*args):
    return run(["sudo", "-n", "nmcli", *args], timeout=20)

def _norm_code(mcc, mnc):
    try:
        return (str(int(str(mcc).strip())), str(int(str(mnc).strip())))
    except ValueError:
        return (str(mcc).strip(), str(mnc).strip())

def _apn_entry(apn_el, name):
    apn = (apn_el.get("value") or "").strip()
    if not apn:
        return None
    auth_el = apn_el.find("authentication")
    auth = ""
    user = ""
    password = ""
    if auth_el is not None:
        auth = (auth_el.get("type") or auth_el.findtext("type") or "").strip().lower()
        user = (auth_el.findtext("username") or "").strip()
        password = (auth_el.findtext("password") or "").strip()
    if not user:
        user = (apn_el.findtext("username") or "").strip()
    if not password:
        password = (apn_el.findtext("password") or "").strip()
    if not auth:
        auth = (apn_el.findtext("authentication") or "").strip().lower()
    if auth and auth not in ("none", "pap", "chap"):
        auth = ""
    dns_els = apn_el.findall("dns")
    dns = ",".join((d.text or "").strip() for d in dns_els if (d.text or "").strip())
    return {"provider": name, "apn": apn, "username": user,
            "password": password, "auth": auth, "dns": dns}

def load_mbpi(path=MBPI_XML):
    """Parse all countries/providers from mobile-broadband-provider-info."""
    db = {}
    try:
        root = ET.parse(path).getroot()
    except Exception:
        return db
    for country in root.findall(".//country"):
        for prov in country.findall("provider"):
            name = (prov.findtext("name") or "").strip()
            for gsm in prov.findall("gsm"):
                ids = [(n.get("mcc", ""), n.get("mnc", "")) for n in gsm.findall("network-id")]
                apns = gsm.findall("apn")
                if not ids or not apns:
                    continue
                chosen = None
                for a in apns:
                    if any((u.get("type") or "").strip().lower() == "internet"
                           for u in a.findall("usage")):
                        chosen = a
                        break
                if chosen is None:
                    chosen = apns[0]
                entry = _apn_entry(chosen, name)
                if not entry:
                    continue
                for mcc, mnc in ids:
                    key = _norm_code(mcc, mnc)
                    db.setdefault(key, []).append(entry)
    return db

def lookup_apn(db, mcc, mnc):
    hits = list(db.get(_norm_code(mcc, mnc), []))
    if not hits and str(mcc).strip() == "470":
        try:
            want = int(mnc)
        except ValueError:
            want = None
        for code, name, apn in BD_APN_FALLBACK:
            if int(code[3:]) == want:
                hits.append({"provider": name, "apn": apn, "username": "",
                             "password": "", "auth": "none", "dns": ""})
    return hits

def resolve_code(db, code):
    code = re.sub(r"[^0-9]", "", code or "")
    if len(code) < 5:
        return []
    return lookup_apn(db, code[:3], code[3:])

def _parse_imsi(imsi, db):
    imsi = re.sub(r"[^0-9]", "", imsi or "")
    if len(imsi) < 5:
        return "", ""
    mcc = imsi[:3]
    rest = imsi[3:]
    if mcc == "470":
        return mcc, rest[:2]
    three = rest[:3]
    if three and lookup_apn(db, mcc, three):
        return mcc, three
    two = rest[:2]
    if lookup_apn(db, mcc, two):
        return mcc, two
    return mcc, (three if mcc in ("302", "310", "311", "312", "313", "314",
                                  "315", "316", "334", "338", "342", "344",
                                  "346", "348", "356", "358", "360", "365",
                                  "366", "376", "708", "722", "732", "750") else two)

def sim_probe(db):
    sim, sim_rc = run(["mmcli", "-m", "0", "--sim=0"], stderr=True)
    modem, modem_rc = run(["mmcli", "-m", "0"], stderr=True)
    info = {"sim_ok": sim_rc == 0, "imsi": "", "mcc": "", "mnc": "",
            "operator": "", "op_code": "", "modem_rc": modem_rc, "modem_err": ""}
    if sim_rc != 0:
        info["modem_err"] = (sim.strip() or modem.strip())[-300:]
    else:
        imsi = field(sim, "imsi")
        if imsi != "n/a":
            info["imsi"] = imsi
            info["mcc"], info["mnc"] = _parse_imsi(imsi, db)
        info["operator"] = field(sim, "operator name")
    op_code = field_any(modem, ["operator code", "operator id"])
    if op_code != "n/a":
        info["op_code"] = re.sub(r"[^0-9]", "", op_code)
    op_name = field(modem, "operator name")
    if info["operator"] in ("", "n/a") and op_name != "n/a":
        info["operator"] = op_name
    if not info["mcc"] and len(info["op_code"]) >= 5:
        info["mcc"], info["mnc"] = info["op_code"][:3], info["op_code"][3:]
    return info

def scan_networks(timeout=30):
    out, rc = run(["mmcli", "-m", "0", "--3gpp-scan"], timeout=timeout, stderr=True)
    nets = []
    seen = set()
    for line in out.splitlines():
        if "|" not in line:
            continue
        parts = [p.strip() for p in line.split("|")]
        code = ""
        idx = -1
        for i, part in enumerate(parts):
            cand = re.sub(r"[\s,]", "", part)
            if re.match(r"^\d{5,6}$", cand):
                code = cand
                idx = i
                break
        if not code:
            continue
        rest = [p for p in parts[idx + 1:] if p]
        statuses = ("current", "available", "forbidden")
        name = ""
        status = ""
        if rest:
            if rest[0].lower() in statuses and len(rest) == 1:
                status = rest[0].lower()
            else:
                name = rest[0]
                if len(rest) > 1:
                    status = rest[-1].lower()
        if code in seen:
            continue
        seen.add(code)
        nets.append({"code": code, "mcc": code[:3], "mnc": code[3:],
                     "name": name or "unknown", "status": status or "available"})
    return nets, rc, out.strip()

def _fallback(value, fallback):
    v = (value or "").strip()
    return fallback if v in ("", "n/a", "--") else v

def _signal_pairs(sig):
    pairs = []
    for line in sig.splitlines():
        if "|" not in line:
            continue
        body = line.split("|", 1)[1].strip()
        if ":" not in body:
            continue
        key, val = body.split(":", 1)
        key = key.strip().lower()
        val = val.strip()
        if not key or key == "refresh rate" or not val:
            continue
        if key in ("rssi", "rsrq", "rsrp", "sinr"):
            label = key.upper()
        else:
            label = key.replace("_", " ").title()
        pairs.append("%s: %s" % (label, val))
    return pairs

def status_text():
    modem, modem_rc = run(["mmcli", "-m", "0"], stderr=True)
    sim, sim_rc = run(["mmcli", "-m", "0", "--sim=0"], stderr=True)
    sig, _ = run(["mmcli", "-m", "0", "--signal-get"])
    lines = []
    lines.append("=== MODEM (ModemManager) ===")
    if modem_rc != 0:
        detail = " | ".join(l.strip() for l in modem.strip().splitlines()
                            if l.strip())[-300:]
        lines.append("Modem not available (mmcli exit %d): %s"
                     % (modem_rc, detail or "(no output)"))
        return "\n".join(lines) + "\n"
    lines.append("Manufacturer:         %s" % field(modem, "manufacturer"))
    lines.append("Model:                %s" % field(modem, "model"))
    lines.append("Firmware revision:    %s" % field(modem, "firmware revision"))
    lines.append("H/W revision:         %s" % field(modem, "h/w revision"))
    lines.append("Equipment ID (IMEI):  %s" % field_any(modem, ["equipment id", "imei"]))
    lines.append("State:                %s" % field(modem, "state"))
    lines.append("Failed reason:        %s" % field(modem, "failed reason"))
    lines.append("Allowed:              %s" % field(modem, "allowed"))
    lines.append("Preferred:            %s" % field(modem, "preferred"))
    lines.append("Current mode:         %s" % field_any(modem, ["current modes", "current mode"]))
    lines.append("Primary port:         %s" % field(modem, "primary port"))
    lines.append("Operator name:        %s" % field(modem, "operator name"))
    lines.append("Operator code:        %s" % field_any(modem, ["operator code", "operator id"]))
    lines.append("Registration state:   %s" % field_any(modem, ["registration state", "registration"]))
    lines.append("")
    lines.append("=== SIM ===")
    if sim_rc == 0:
        lines.append("SIM identifier: %s" % field(sim, "sim identifier"))
        lines.append("IMSI:           %s" % field(sim, "imsi"))
        lines.append("ICCID:          %s" % field(sim, "iccid"))
        lines.append("Operator name:  %s" % field(sim, "operator name"))
        lines.append("SIM state:      %s" % field(sim, "sim state"))
        lines.append("PIN state:      %s" % field(sim, "pin state"))
        eid = field(sim, "eid")
        if eid not in ("", "n/a", "--"):
            lines.append("EID:            %s" % eid)
    else:
        lines.append("No SIM detected / SIM not ready")
    lines.append("")
    lines.append("=== SIGNAL (mmcli -m 0 --signal-get) ===")
    pairs = _signal_pairs(sig)
    if pairs:
        for i in range(0, len(pairs), 4):
            lines.append("   |   ".join(pairs[i:i + 4]))
    else:
        lines.append("Signal data not available")
    lines.append("")
    lines.append("=== LTE CONNECTION (NetworkManager profile 'lte') ===")
    lines.append("Connection:   %s" % nmget("connection.id"))
    lines.append("UUID:         %s" % nmget("connection.uuid"))
    lines.append("State:        %s" % nmget("general.state"))
    lines.append("Device:       %s" % _fallback(nmget("general.device"), "(not active)"))
    lines.append("APN:          %s" % nmget("gsm.apn"))
    lines.append("Username:     %s" % _fallback(nmget("gsm.username"), "(none)"))
    lines.append("Auth:         %s" % nmget("gsm.auth"))
    lines.append("IP type:      %s" % nmget("gsm.ip-type"))
    lines.append("Autoconnect:  %s" % nmget("connection.autoconnect"))
    return "\n".join(lines) + "\n"

def message(msg, title="LTE / SIM Manager", kind="info"):
    run(["yad", "--" + kind, "--no-markup", "--title=" + title, "--width=420",
         "--text=" + msg, "--button=OK:0"], timeout=120)

def ussd_precheck():
    modem, rc = run(["mmcli", "-m", "0"], stderr=True)
    if rc != 0 or field(modem, "state") == "n/a":
        detail = modem.strip()[-400:] or "(no output)"
        return False, ("USSD needs a modem, a SIM and network registration.\n\n"
                       "Modem not available (mmcli exit %d):\n%s" % (rc, detail))
    state = field(modem, "state")
    fail = field(modem, "failed reason")
    sim, sim_rc = run(["mmcli", "-m", "0", "--sim=0"], stderr=True)
    sim_state = field(sim, "sim state") if sim_rc == 0 else "n/a"
    why = []
    if sim_rc != 0:
        why.append("SIM not detected / not ready (mmcli --sim=0 exit %d)" % sim_rc)
    elif sim_state not in ("ready", "n/a"):
        why.append("SIM state is '%s', not ready" % sim_state)
    if fail not in ("n/a", "none", "unknown"):
        why.append("fail reason: %s" % fail)
    if state not in ("registered", "connected"):
        why.append("modem state is '%s', must be registered" % state)
    if why:
        return False, ("USSD needs a SIM and network registration.\n\n"
                       "Modem state: %s\nSIM state: %s\nFail reason: %s\n\n%s"
                       % (state, sim_state, fail, "\n".join(why)))
    return True, ""

def _checked(value):
    return value.strip().upper() in ("TRUE", "1", "YES", "ON")

def auto_apn():
    db = load_mbpi()
    cur_apn = nmget("gsm.apn")
    if cur_apn == "n/a":
        cur_apn = ""
    info = sim_probe(db)
    code_str = (info["mcc"] + "/" + info["mnc"]) if info["mcc"] else "not detected"
    lines = [
        "Detected SIM / modem",
        "SIM detected: %s" % ("yes" if info["sim_ok"] else "no"),
        "IMSI: %s" % (info["imsi"] or "n/a"),
        "MCC/MNC: %s" % code_str,
        "Operator: %s" % (info["operator"] or "n/a"),
        "Current LTE APN: %s" % (cur_apn or "(none)"),
    ]
    if not info["sim_ok"]:
        lines += ["", "Operator detection requires a SIM and network registration.",
                  "Bangladesh (MCC 470) fallback APNs are available below."]
    header = "\n".join(lines)
    out, frc = run([
        "yad", "--form", "--title=Auto APN", "--no-markup",
        "--text=" + header + "\n\nOptions:",
        "--field=Show all available networks:CHK",
        "--field=Connect after apply:CHK",
        "--separator=|", "--width=680",
        "--button=Continue:0", "--button=Cancel:1",
        "TRUE" if info["sim_ok"] else "FALSE", "FALSE"
    ], timeout=None)
    if frc != 0:
        return
    parts = out.rstrip("\r\n").split("|")
    while len(parts) < 2:
        parts.append("")
    show_all = _checked(parts[0])
    connect_now = _checked(parts[1])

    candidates = []
    seen = set()

    def add_candidate(entry, code, provider, tag):
        apn = (entry.get("apn") or "").strip()
        if not apn or (apn, code) in seen:
            return
        seen.add((apn, code))
        label = "%s - %s [%s/%s]%s" % (apn, provider or "unknown",
                                      code[:3], code[3:], tag)
        label = re.sub(r"[!:|]", " ", label).strip()
        item = dict(entry)
        item.update({"label": label, "provider": provider or "unknown", "code": code})
        candidates.append(item)

    if info["mcc"] and info["mnc"]:
        code = info["mcc"] + info["mnc"]
        for e in lookup_apn(db, info["mcc"], info["mnc"]):
            add_candidate(e, code, e.get("provider") or info["operator"], " (SIM)")

    scan_text = []
    if show_all:
        nets, rc, out = scan_networks(timeout=30)
        if rc != 0 or not nets:
            detail = out[-500:] if out else "(no output)"
            why = header + "\n\nNetwork scan unavailable (mmcli exit %d):\n%s" % (rc, detail)
            if "not enabled" in out.lower() or not info["sim_ok"]:
                why += ("\n\nOperator detection requires a SIM and network registration. "
                        "Showing database / Bangladesh fallback APNs.")
            message(why, title="Network scan unavailable")
            scan_text.append("Network scan unavailable (mmcli exit %d)." % rc)
        else:
            scan_text.append("Available networks (mmcli --3gpp-scan):")
            for net in nets:
                entries = resolve_code(db, net["code"])
                apn_txt = ", ".join(sorted({e["apn"] for e in entries})) if entries else "unknown"
                scan_text.append("%s/%s | %s | %s | APN: %s"
                                 % (net["mcc"], net["mnc"], net["name"], net["status"], apn_txt))
                for e in entries:
                    disp = net["name"] if net["name"] != "unknown" else e.get("provider")
                    add_candidate(e, net["code"], disp, " (" + net["status"] + ")")
    else:
        scan_text.append("Network scan skipped.")

    bd_lines = ["Bangladesh (MCC 470) fallback APN table:"]
    for bcode, bname, bapn in BD_APN_FALLBACK:
        bd_lines.append("%s/%s | %s | %s" % (bcode[:3], bcode[3:], bname, bapn))
        hits = [x for x in lookup_apn(db, bcode[:3], bcode[3:]) if x["apn"] == bapn]
        base = hits[0] if hits else {"apn": bapn, "provider": bname, "username": "",
                                     "password": "", "auth": "none", "dns": ""}
        add_candidate(dict(base, provider=bname), bcode, bname, "")

    if not candidates:
        message("No candidate APN available.", title="Auto APN", kind="error")
        return
    # Step-2 text is compact so the dialog fits 1280x720 with title bar + panel.
    compact_header = [
        "SIM detected: %s | MCC/MNC: %s | Operator: %s | Current LTE APN: %s" % (
            "yes" if info["sim_ok"] else "no", code_str,
            info["operator"] or "n/a", cur_apn or "(none)"),
        "IMSI: %s" % (info["imsi"] or "n/a"),
    ]
    if not info["sim_ok"]:
        compact_header.append(
            "Operator detection requires a SIM and network registration.")
    bd_summary = "BD fallback APNs (MCC 470): " + " | ".join(
        "%s/%s %s %s" % (bcode[:3], bcode[3:], bname, bapn)
        for bcode, bname, bapn in BD_APN_FALLBACK)
    cand_summary = "Candidate APNs available: %d (choose from the dropdown below)." % len(candidates)
    # Keep the dialog within 720 px: show at most 8 network lines (scan_text[0]
    # is the section title); the dropdown still lists candidates for every net.
    shown_scan = list(scan_text)
    if len(shown_scan) > 9:
        extra = len(shown_scan) - 9
        shown_scan = shown_scan[:9] + [
            "... (+%d more networks; all are still listed in the dropdown below.)" % extra]
    form_text = "\n\n".join(["\n".join(compact_header), "\n".join(shown_scan),
                             bd_summary, cand_summary])
    labels = "!".join(c["label"] for c in candidates)
    # yad 0.40: combo choices must be passed as a positional arg (the inline
    # "CB(...)" syntax is not a valid type token and renders as a text entry).
    out, frc = run([
        "yad", "--form", "--title=Auto APN - Select APN", "--no-markup",
        "--text=" + form_text,
        "--field=Candidate APN:CB",
        "--field=Manual APN",
        "--separator=|", "--width=780",
        "--button=Apply:0", "--button=Cancel:1",
        labels, ""
    ], timeout=None)
    if frc != 0:
        return
    parts = out.rstrip("\r\n").split("|")
    while len(parts) < 2:
        parts.append("")
    sel_label = parts[0].strip()
    manual = parts[1].strip()
    manual_flag = bool(manual)
    if manual_flag:
        if re.search(r'["\r\n]', manual):
            message("Invalid APN: double-quote and newline characters are not allowed.",
                    title="Auto APN", kind="error")
            return
        chosen = {"apn": manual, "provider": "manual", "username": "",
                  "password": "", "auth": ""}
    else:
        chosen = next((c for c in candidates if c["label"] == sel_label), None)
    if not chosen or not chosen.get("apn"):
        message("No valid APN selected.", title="Auto APN", kind="error")
        return

    before = cur_apn or "(none)"
    args = ["con", "modify", "lte", "gsm.apn", chosen["apn"]]
    if not manual_flag:
        user = (chosen.get("username") or "").strip()
        pwd = (chosen.get("password") or "").strip()
        auth = (chosen.get("auth") or "").strip().lower()
        if user or pwd:
            args += ["gsm.username", user, "gsm.password", pwd]
        if auth in ("none", "pap", "chap"):
            args += ["gsm.auth", auth]
    out2, code = sudo_nm(*args)
    after = nmget("gsm.apn")
    text = ("APN apply result (nmcli exit %d)\n"
            "Before: %s\nAfter: %s\nProfile: lte\nSelected APN: %s\nProvider: %s\n\n%s"
            % (code, before, after, chosen["apn"], chosen.get("provider") or "unknown",
               (out2.strip()[-600:] or "(no output)")))
    if connect_now:
        up_out, up_rc = sudo_nm("con", "up", "lte")
        text += "\n\nConnect now (nmcli exit %d):\n%s" % (
            up_rc, up_out.strip()[-600:] or "(no output)")
    message(text, title="Auto APN result", kind="info" if code == 0 else "error")

def main():
    while True:
        text = status_text()
        height = max(300, min(640, 48 + 15 * len(text.splitlines())))
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write(text)
            path = f.name
        try:
            p = subprocess.run([
                "yad", "--text-info", "--title=LTE / SIM Manager",
                "--fontname=Monospace 9", "--width=1260", "--height=%d" % height,
                "--filename=" + path, "--buttons-layout=center",
                "--button=Connect:2", "--button=Disconnect:3",
                "--button=Set APN:4", "--button=Auto APN:10",
                "--button=Autoconn:5", "--button=SIM PIN:6",
                "--button=Mode:9", "--button=USSD:8",
                "--button=Refresh:7", "--button=Close:0"
            ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            rc = p.returncode
        except Exception as e:
            message("Could not open LTE Manager window: %s" % e, kind="error")
            return
        finally:
            try: os.unlink(path)
            except OSError: pass
        if rc in (0, 1, 252):
            return
        if rc == 2:
            out, code = sudo_nm("con", "up", "lte")
            message("Connect LTE (exit %d):\n%s" % (code, out[-600:]))
        elif rc == 3:
            out, code = sudo_nm("con", "down", "lte")
            message("Disconnect LTE (exit %d):\n%s" % (code, out[-600:]))
        elif rc == 4:
            cur_apn = nmget("gsm.apn")
            cur_user = nmget("gsm.username")
            cur_auth = nmget("gsm.auth").lower()
            if cur_apn == "n/a":
                cur_apn = ""
            if cur_user == "n/a":
                cur_user = ""
            if cur_auth not in ("none", "pap", "chap"):
                cur_auth = "none"
            auth_items = []
            for item in ("none", "pap", "chap"):
                auth_items.append(("^" if item == cur_auth else "") + item)
            out, frc = run([
                "yad", "--form", "--title=Set APN (LTE profile)", "--no-markup",
                "--text=Current APN: %s\nCurrent username: %s\nCurrent auth: %s\n"
                % (cur_apn or "(none)", cur_user or "(none)", cur_auth),
                "--field=APN", "--field=Username",
                # choices go in the 3rd positional ("^" preselects current)
                "--field=Auth:CB",
                "--separator=|", "--width=520",
                "--button=Save:0", "--button=Cancel:1",
                cur_apn, cur_user, "!".join(auth_items)
            ], timeout=None)
            if frc == 0:
                parts = out.rstrip("\r\n").split("|")
                while len(parts) < 3:
                    parts.append("")
                new_apn = parts[0].strip()
                new_user = parts[1].strip()
                new_auth = parts[2].strip().lower()
                if new_auth not in ("none", "pap", "chap"):
                    new_auth = "none"
                args = ["con", "modify", "lte"]
                if new_apn:
                    args += ["gsm.apn", new_apn]
                args += ["gsm.username", new_user, "gsm.auth", new_auth]
                out2, code = sudo_nm(*args)
                message("LTE profile updated (exit %d):\nAPN: %s\nUsername: %s\nAuth: %s\n%s"
                        % (code, new_apn or "(unchanged)", new_user or "(empty)",
                           new_auth, out2[-400:]))
        elif rc == 5:
            cur = nmget("connection.autoconnect")
            new = "no" if cur == "yes" else "yes"
            out, code = sudo_nm("con", "modify", "lte", "connection.autoconnect", new)
            message("LTE autoconnect -> %s (exit %d)" % (new, code))
        elif rc == 6:
            out, frc = run(["yad", "--entry", "--title=SIM PIN", "--no-markup",
                            "--text=Enter SIM PIN (blank to clear):",
                            "--entry-label=PIN", "--hide-text",
                            "--button=Unlock:0", "--button=Cancel:1"], timeout=None)
            if frc == 0:
                pin = out.strip()
                if pin:
                    res, code = run(["sudo", "-n", "mmcli", "-m", "0", "--sim=0", "--pin=" + pin], timeout=20)
                else:
                    res, code = run(["sudo", "-n", "mmcli", "-m", "0", "--sim=0", "--pin=0"], timeout=20)
                message("SIM PIN result (exit %d):\n%s" % (code, res[-600:]))
        elif rc == 9:
            modem, _ = run(["mmcli", "-m", "0"])
            cur_allowed = field(modem, "allowed")
            # yad 0.40 combo choices are a positional arg; "^item" preselects
            # the currently allowed mode.
            mode_items = ["4g", "3g", "3g,4g"]
            cur_set = {p for p in re.split(r"[|,]", cur_allowed) if p}
            mode_pos = "!".join(
                ("^" + m) if cur_set and {p for p in m.split(",")} == cur_set else m
                for m in mode_items)
            out, frc = run([
                "yad", "--form", "--title=Allowed Mode", "--no-markup",
                "--text=Current allowed modes: %s\nSelect allowed LTE/modem modes:"
                % cur_allowed.replace("|", ", "),
                "--field=Allowed mode:CB",
                "--separator=|", "--width=420",
                "--button=Apply:0", "--button=Cancel:1",
                mode_pos
            ], timeout=None)
            if frc == 0:
                sel = out.rstrip("\r\n").split("|")[0].strip()
                mode_map = {"4g": "4g", "3g": "3g", "3g,4g": "3g|4g"}
                if sel in mode_map:
                    res, code = run(["sudo", "-n", "mmcli", "-m", "0",
                                     "--set-allowed-modes=" + mode_map[sel]],
                                    timeout=20, stderr=True)
                    message("Allowed modes -> %s (mmcli exit %d):\n%s"
                            % (sel, code, res.strip()[-600:] or "(no output)"))
                else:
                    message("Invalid allowed mode selection: %s" % sel,
                            title="Allowed Mode", kind="error")
        elif rc == 10:
            auto_apn()
        elif rc == 8:
            try:
                p = subprocess.run(["yad", "--entry", "--title=Send USSD", "--no-markup",
                                    "--text=Enter USSD code (e.g. *100#):",
                                    "--entry-label=USSD",
                                    "--button=Send:0", "--button=Cancel:1"],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   text=True, errors="replace")
            except Exception as e:
                message("Could not open USSD input: %s" % e, title="Send USSD", kind="error")
                continue
            code = p.stdout.strip() if p.returncode == 0 else ""
            if not code:
                continue
            if any(c in code for c in '"\r\n'):
                message("Invalid USSD code: double-quote and newline characters are not allowed.",
                        title="Send USSD", kind="error")
                continue
            ok, why = ussd_precheck()
            if not ok:
                message(why, title="USSD unavailable")
                continue
            out, code_rc = run(["sudo", "-n", "mmcli", "-m", "0",
                                '--command=AT+CUSD=1,"' + code + '"'],
                               timeout=20, stderr=True)
            out = out.strip()
            if len(out) > 700:
                out = "..." + out[-700:]
            if code_rc == 0:
                text = "USSD code sent: %s\nAT+CUSD=1 exit %d\n%s" % (
                    code, code_rc, out or "(no output)")
                # Do not send AT+CUSD=2: per 27.007 it cancels the USSD session,
                # it is not a response read. Rely on AT+CUSD=1 output / URC only.
                if "+CUSD:" not in out:
                    text += ("\n\nNote: no network text (+CUSD) returned by mmcli; some modems "
                             "report the USSD response asynchronously (URC) - verify on real SIM.")
                message(text[-1500:], title="USSD response")
            else:
                text = "USSD send failed: %s\nAT+CUSD=1 exit %d\n%s" % (
                    code, code_rc, out or "(no output)")
                message(text[-1500:], title="USSD failed", kind="error")

if __name__ == "__main__":
    main()
