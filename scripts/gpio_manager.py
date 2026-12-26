#!/usr/bin/env python3
"""GPIO Manager for OpenStick (libgpiod v2 + yad).

WARNING: On MSM8916 most SoC pins are multiplexed (Wi-Fi/eMMC/UART/LEDs/USB).
Only unclaimed lines are shown as controllable, and there is no external GPIO
header on the stick - physical pins are internal test pads (soldering required).
"""
import os, subprocess, sys, tempfile
import gpiod

os.environ.setdefault("DISPLAY", ":1")
CHIPS = ["/dev/gpiochip0", "/dev/gpiochip1", "/dev/gpiochip2"]

def yad(*args, timeout=120):
    return subprocess.run(["yad", *args], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True, timeout=timeout)

def message(text, title="GPIO Manager"):
    yad("--info", "--title=" + title, "--width=460", "--text=" + text, "--button=OK:0")

def overview():
    lines = ["OpenStick GPIO (MSM8916 / HMUF02)",
             "WARNING: No external GPIO header - pins are internal test pads.",
             "Do NOT drive lines owned by a kernel consumer. Changing muxed pins",
             "can break Wi-Fi, storage, USB or boot. Use at your own risk.",
             ""]
    for path in CHIPS:
        if not os.path.exists(path):
            continue
        try:
            chip = gpiod.Chip(path)
            info = chip.get_info()
            lines.append("=== %s (%s) - %d lines ===" % (info.name, info.label, info.num_lines))
            free = 0
            used = 0
            for off in range(info.num_lines):
                li = chip.get_line_info(off)
                if li.used:
                    used += 1
                    lines.append("  %3d  %-9s consumer=%s%s" % (
                        off, "USED", li.consumer or "unknown",
                        " [" + li.name + "]" if li.name else ""))
                else:
                    free += 1
            lines.append("  Free (unclaimed) lines: %d | Kernel-owned: %d" % (free, used))
            lines.append("")
            chip.close()
        except Exception as e:
            lines.append("%s: ERROR %s" % (path, e))
    lines.append("Use 'Read Line' to sample a free input or 'Set Output' to drive a free line.")
    return "\n".join(lines) + "\n"

def read_line(chip_path, offset):
    chip = gpiod.Chip(chip_path)
    li = chip.get_line_info(offset)
    if li.used:
        chip.close()
        return "Line %d on %s is owned by '%s' - refusing to access." % (offset, os.path.basename(chip_path), li.consumer)
    settings = gpiod.LineSettings(direction=gpiod.line.Direction.INPUT)
    req = chip.request_lines(consumer="gpio-manager", config={offset: settings})
    val = req.get_value(offset)
    req.release()
    chip.close()
    return "%s line %d (bias=%s): %s (%d)" % (os.path.basename(chip_path), offset,
                                              li.bias, "HIGH" if val else "LOW", int(val))

def set_line(chip_path, offset, value):
    chip = gpiod.Chip(chip_path)
    li = chip.get_line_info(offset)
    if li.used:
        chip.close()
        return "Refused: line %d is owned by '%s'." % (offset, li.consumer)
    settings = gpiod.LineSettings(direction=gpiod.line.Direction.OUTPUT, output_value=value)
    req = chip.request_lines(consumer="gpio-manager", config={offset: settings})
    req.set_value(offset, value)
    got = req.get_value(offset)
    req.release()
    chip.close()
    return "%s line %d set to %s (readback=%s)" % (os.path.basename(chip_path), offset,
                                                   "HIGH" if value else "LOW",
                                                   "HIGH" if got else "LOW")

def choose_line():
    # yad 0.40 has no inline default syntax: field values come from
    # positional args in field order (Chip list first, then offset "0").
    p = yad("--form", "--title=Select GPIO Line", "--width=380",
            "--field=Chip:CB", "gpiochip0!gpiochip1!gpiochip2",
            "--field=Line offset", "--button=OK:0", "--button=Cancel:1",
            "0")
    if p.returncode != 0:
        return None
    fields = p.stdout.strip().split("|")
    return "/dev/" + fields[0], int(fields[1])

def main():
    while True:
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
            f.write(overview())
            path = f.name
        try:
            p = yad("--text-info", "--title=GPIO Manager (OpenStick)",
                    "--width=640", "--height=440", "--filename=" + path,
                    "--buttons-layout=center",
                    "--button=Read Line:2", "--button=Set Output HIGH:3",
                    "--button=Set Output LOW:4", "--button=Refresh:5",
                    "--button=Close:0")
            rc = p.returncode
        finally:
            try: os.unlink(path)
            except OSError: pass
        if rc in (0, 1, 252):
            return
        try:
            if rc == 2:
                sel = choose_line()
                if sel: message(read_line(*sel))
            elif rc in (3, 4):
                sel = choose_line()
                if sel: message(set_line(sel[0], sel[1], 1 if rc == 3 else 0))
        except Exception as e:
            message("GPIO error: %s" % e)

if __name__ == "__main__":
    main()
