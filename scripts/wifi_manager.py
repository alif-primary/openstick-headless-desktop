#!/usr/bin/env python3
"""Wi-Fi Manager for OpenStick - scan & join any network via nmcli + yad."""
import os, subprocess, sys

os.environ.setdefault("DISPLAY", ":1")

def run(cmd, timeout=25):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout, text=True, errors="replace")
        return p.stdout.strip(), p.returncode, p.stderr.strip()
    except Exception as e:
        return "", 1, str(e)

def yad(*args, timeout=180):
    return subprocess.run(["yad", *args], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, timeout=timeout)

def message(msg, title="Wi-Fi Manager"):
    yad("--info", "--title=" + title, "--width=450", "--text=" + msg, "--button=OK:0")

def scan():
    out, rc, _ = run(["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY",
                      "dev", "wifi", "list", "--rescan", "yes"], timeout=30)
    nets = {}
    for line in out.splitlines():
        parts = line.split(":")
        if len(parts) < 4:
            continue
        cur, ssid, sig, sec = parts[0], ":".join(parts[1:-2]), parts[-2], parts[-1]
        if not ssid or ssid == "--":
            continue
        try: sig = int(sig)
        except ValueError: sig = 0
        if ssid not in nets or sig > nets[ssid][0] or cur == "*":
            nets[ssid] = (sig, sec, cur == "*")
    return sorted(nets.items(), key=lambda x: -x[1][0])

def status():
    st, _, _ = run(["nmcli", "-t", "-f", "DEVICE,STATE,CONNECTION", "dev", "status"])
    wlan = next((l for l in st.splitlines() if l.startswith("wlan0:")), "wlan0:disconnected:")
    lines = ["OpenStick Wi-Fi Manager", "", "wlan0: " + wlan.replace(":", "  |  "), "",
             "=== Available Networks (scan) ==="]
    nets = scan()
    if not nets:
        lines.append("No networks found - move closer to an AP or try Refresh.")
    else:
        for ssid, (sig, sec, cur) in nets:
            bars = "#" * max(1, min(5, sig // 20))
            lines.append("  %-28s %3d%% %-7s %s%s" % (ssid[:28], sig, bars,
                         sec if sec else "OPEN", "  [ACTIVE]" if cur else ""))
    return "\n".join(lines) + "\n", nets

def saved_connections():
    out, _, _ = run(["nmcli", "-t", "-f", "NAME,TYPE,AUTOCONNECT", "con", "show"])
    return [l.split(":")[0] for l in out.splitlines() if ":802-11-wireless:" in l]

def join(nets):
    if not nets:
        message("No networks available. Try Refresh."); return
    combo = "!".join(s for s, _ in nets)
    p = yad("--form", "--title=Join Wi-Fi Network", "--width=420",
            "--field=Network:CB", combo, "--button=Join:0", "--button=Cancel:1")
    if p.returncode != 0: return
    ssid = p.stdout.strip().split("|")[0].strip()
    if not ssid: return
    sec = dict(nets).get(ssid, ("", "", False))[1]
    password = ""
    if sec and sec != "--":
        q = yad("--entry", "--title=Wi-Fi Password",
                "--text=Password for '%s':" % ssid, "--entry-label=Password",
                "--hide-input", "--button=Join:0", "--button=Cancel:1")
        if q.returncode != 0: return
        password = q.stdout.rstrip("\n")
    name = "wifi-" + ssid
    cmd = ["sudo", "nmcli", "dev", "wifi", "connect", ssid, "name", name]
    if password: cmd += ["password", password]
    out, rc, err = run(cmd, timeout=45)
    if rc == 0:
        run(["sudo", "nmcli", "con", "modify", name, "connection.autoconnect-priority", "30"])
    message("Join '%s': %s\n%s%s" % (ssid, "OK" if rc == 0 else "FAILED (exit %d)" % rc,
                                     out[-400:], ("\n" + err[-300:]) if err else ""))

def manage_saved():
    names = saved_connections()
    if not names:
        message("No saved Wi-Fi profiles."); return
    p = yad("--form", "--title=Saved Wi-Fi Networks", "--width=400",
            "--field=Profile:CB", "!".join(names),
            "--button=Activate:2", "--button=Forget:3", "--button=Cancel:1")
    if p.returncode not in (2, 3): return
    name = p.stdout.strip().split("|")[0].strip()
    if p.returncode == 2:
        out, rc, _ = run(["sudo", "nmcli", "con", "up", name], timeout=45)
        message("Activate '%s': %s\n%s" % (name, "OK" if rc == 0 else "FAILED", out[-400:]))
    else:
        out, rc, _ = run(["sudo", "nmcli", "con", "delete", name], timeout=20)
        message("Forget '%s': %s" % (name, "OK" if rc == 0 else out[-300:]))

def main():
    while True:
        text, nets = status()
        with open("/tmp/wifi-manager-status.txt", "w", encoding="utf-8") as f:
            f.write(text)
        p = yad("--text-info", "--title=Wi-Fi Manager (OpenStick)",
                "--width=620", "--height=420", "--buttons-layout=center",
                "--filename=/tmp/wifi-manager-status.txt",
                "--button=Join Network:2", "--button=Saved Profiles:3",
                "--button=Disconnect:4", "--button=Refresh:5",
                "--button=Advanced Editor:6", "--button=Close:0")
        rc = p.returncode
        if rc in (0, 1, 252): return
        if rc == 2: join(nets)
        elif rc == 3: manage_saved()
        elif rc == 4:
            out, r, _ = run(["sudo", "nmcli", "dev", "disconnect", "wlan0"], timeout=20)
            message("Disconnected wlan0 (exit %d)" % r)
        elif rc == 6:
            subprocess.Popen(["nm-connection-editor"], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)

if __name__ == "__main__":
    main()
