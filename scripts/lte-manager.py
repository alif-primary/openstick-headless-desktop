#!/usr/bin/env python3
"""LTE / SIM Manager for OpenStick - ModemManager + NetworkManager via yad."""
import os, re, subprocess, sys, tempfile

os.environ.setdefault("DISPLAY", ":1")

def run(cmd, timeout=12):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout, text=True, errors="replace")
        return re.sub(r"\x1b\[[0-9;]*[mK]", "", p.stdout), p.returncode
    except Exception as e:
        return str(e), 1

def field(text, key):
    m = re.search(r"\|\s*" + re.escape(key) + r":\s*(.+)", text)
    return m.group(1).strip() if m else "n/a"

def nmget(prop, con="lte"):
    out, rc = run(["nmcli", "-g", prop, "con", "show", con])
    return out.strip() if rc == 0 else "n/a"

def sudo_nm(*args):
    return run(["sudo", "nmcli", *args], timeout=20)

def status_text():
    modem, _ = run(["mmcli", "-m", "0"])
    sim, sim_rc = run(["mmcli", "-m", "0", "--sim=0"])
    sig, _ = run(["mmcli", "-m", "0", "--signal-get"])
    lines = []
    lines.append("=== MODEM (ModemManager) ===")
    lines.append("Model:        %s" % field(modem, "model"))
    lines.append("IMEI:         %s" % field(modem, "imei"))
    lines.append("State:        %s" % field(modem, "state"))
    if field(modem, "failed reason") != "n/a":
        lines.append("Fail reason:  %s" % field(modem, "failed reason"))
    lines.append("Allowed:      %s" % field(modem, "allowed"))
    lines.append("Preferred:    %s" % field(modem, "preferred"))
    lines.append("")
    lines.append("=== SIM ===")
    if sim_rc == 0:
        for k in ["sim identifier", "imsi", "iccid", "operator name", "sim state", "pin state", "eid"]:
            v = field(sim, k)
            if v != "n/a":
                lines.append("%-13s %s" % (k.title() + ":", v))
    else:
        lines.append("No SIM detected / SIM not ready")
    lines.append("")
    lines.append("=== LTE CONNECTION (NetworkManager) ===")
    lines.append("Profile:      %s" % nmget("connection.id"))
    lines.append("State:        %s" % nmget("general.state"))
    lines.append("APN:          %s" % nmget("gsm.apn"))
    lines.append("Autoconnect:  %s" % nmget("connection.autoconnect"))
    lines.append("Username:     %s" % nmget("gsm.username"))
    lines.append("")
    if "Signal" in sig:
        lines.append("=== SIGNAL ===")
        for l in sig.splitlines():
            if "|" in l:
                lines.append(l.strip())
    return "\n".join(lines) + "\n"

def message(msg, title="LTE / SIM Manager"):
    run(["yad", "--info", "--title=" + title, "--width=420", "--text=" + msg,
         "--button=OK:0"], timeout=120)

def main():
    while True:
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write(status_text())
            path = f.name
        try:
            p = subprocess.run([
                "yad", "--text-info", "--title=LTE / SIM Manager",
                "--font=Monospace 10", "--width=580", "--height=380",
                "--filename=" + path, "--buttons-layout=center",
                "--button=Connect LTE:2", "--button=Disconnect LTE:3",
                "--button=Set APN:4", "--button=Autoconnect:5",
                "--button=SIM PIN:6", "--button=Refresh:7", "--button=Close:0"
            ], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            rc = p.returncode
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
            apn = nmget("gsm.apn")
            p = subprocess.run(["yad", "--entry", "--title=Set APN", "--text=Enter your carrier APN:",
                                "--entry-label=APN", "--entry-text=" + ("" if apn == "n/a" else apn),
                                "--button=Save:0", "--button=Cancel:1"],
                               stdout=subprocess.PIPE, text=True)
            if p.returncode == 0:
                new = p.stdout.strip().strip('"')
                if new:
                    out, code = sudo_nm("con", "modify", "lte", "gsm.apn", new)
                    message("APN set to '%s' (exit %d)\n%s" % (new, code, out[-400:]))
        elif rc == 5:
            cur = nmget("connection.autoconnect")
            new = "no" if cur == "yes" else "yes"
            out, code = sudo_nm("con", "modify", "lte", "connection.autoconnect", new)
            message("LTE autoconnect -> %s (exit %d)" % (new, code))
        elif rc == 6:
            p = subprocess.run(["yad", "--entry", "--title=SIM PIN", "--text=Enter SIM PIN (blank to clear):",
                                "--entry-label=PIN", "--hide-input",
                                "--button=Unlock:0", "--button=Cancel:1"],
                               stdout=subprocess.PIPE, text=True)
            if p.returncode == 0:
                pin = p.stdout.strip()
                if pin:
                    out, code = run(["sudo", "mmcli", "-m", "0", "--sim=0", "--pin=" + pin], timeout=20)
                else:
                    out, code = run(["sudo", "mmcli", "-m", "0", "--sim=0", "--pin=0"], timeout=20)
                message("SIM PIN result (exit %d):\n%s" % (code, out[-600:]))

if __name__ == "__main__":
    main()
