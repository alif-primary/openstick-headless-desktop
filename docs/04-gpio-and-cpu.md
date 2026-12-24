# 04 — GPIO and CPU: what is exposed, what is safe, and what is future work

This page records exactly what was discovered on the device: the GPIO chips and
lines, why most of them cannot be used, how the GPIO Manager app works, and the
CPU frequency reality (max stock OPP 998.4 MHz). **Overclocking and thermal
mods are future work — nothing in this section was applied to the device.**

---

## 1. GPIO chips on the OpenStick (MSM8916 / HMUF02)

Evidence captured by `gpioinfo` and the GPIO Manager app:

| Chip | Label | Lines | Notes |
|------|-------|-------|-------|
| `/dev/gpiochip0` | `1000000.pinctrl` | **122** | MSM8916 TLMM pinctrl block; 8 lines kernel-owned, 114 unclaimed |
| `/dev/gpiochip1` | `200f000.spmi:pmic@0:...` (PMIC block) | **4** | PMIC, all 4 free/unclaimed |
| `/dev/gpiochip2` | `200f000.spmi:pmic@0:...` (PMIC block) | **4** | PMIC, all 4 free/unclaimed |

### 1.1 Kernel-owned lines on gpiochip0 (protected)

Eight lines are requested by kernel consumers and **must not** be driven from
user space:

| Offset | Line name | Consumer |
|--------|-----------|----------|
| 12 | | `esim3_en` |
| 14 | | `esim2_en` |
| 37 | | `Restart` |
| 71 | `green:wlan` | LED / `leds-gpio` (used by the green LED) |
| 72 | `red:power` | LED (red power LED) |
| 73 | `blue:wan` | LED (blue WAN LED) |
| 114 | | `sim_hotplug` |
| 119 | | `esim1_en` |

(line names blank in the listing mean the kernel consumer does not name the
line; the consumer string above is what `gpioinfo` / libgpiod reports.)

![GPIO Manager overview](images/verify_gpio2.png)

### 1.2 There is NO external GPIO header

- The stick has **no pin header**. Physical GPIO pins exist only as **internal
  test pads on the PCB** — using them requires **soldering** wires.
- Most MSM8916 pins are **muxed** (Wi-Fi, eMMC, UART, USB, LEDs, SIM, buttons).
  Reconfiguring a muxed pin can break Wi-Fi, storage, USB or boot.
- Of the 122 pinctrl lines, 114 are "free (unclaimed)" in the kernel's view — that
  does **not** mean they are all safe to drive: some are peripherals owned by
  other drivers muxed to non-GPIO functions, or test pads with no function
  available externally.
- The PMIC chips (`gpiochip1`, `gpiochip2`, 4 lines each) are free in the kernel,
  but they are likewise not brought out to a header.

**Bottom line:** treat GPIO as advanced, risky, and mostly internal. Use
`gpio-manager` to inspect; only experiment on free lines with a multimeter and
at your own risk.

---

## 2. GPIO Manager app (`/usr/local/bin/gpio-manager`)

`scripts/gpio_manager.py` is a **libgpiod v2** (Python `gpiod`) + `yad` GUI.

### 2.1 Install

```bash
sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  python3-libgpiod gpiod yad
sudo install -m 0644 scripts/gpio_manager.py /usr/local/lib/gpio_manager.py
sudo tee /usr/local/bin/gpio-manager >/dev/null <<'EOF'
#!/usr/bin/env bash
exec sudo python3 /usr/local/lib/gpio_manager.py "$@"
EOF
sudo chmod +x /usr/local/bin/gpio-manager
```

The wrapper runs it under `sudo` because `/dev/gpiochip*` is root-owned unless
the udev rule below is installed.

### 2.2 Permissions: `99-gpio-user.rules`

`/etc/udev/rules.d/99-gpio-user.rules`:

```
SUBSYSTEM=="gpio", KERNEL=="gpiochip*", GROUP="gpio", MODE="0660"
```

```bash
sudo groupadd -f gpio
sudo usermod -aG gpio user        # re-login (or reboot) for the group to apply
sudo udevadm control --reload-rules
```

This makes `/dev/gpiochip*` group `gpio` mode `0660` so the `user` account can
use `gpiod` tools and Python without sudo. The `gpio-manager` wrapper still uses
`sudo` (and yad is run from the same process to keep it simple).

### 2.3 What the app does

- Builds an overview for each of `/dev/gpiochip0`, `/dev/gpiochip1`,
  `/dev/gpiochip2`:
  - `gpiod.Chip(path).get_info()` → `info.name`, `info.label`, `info.num_lines`;
  - for each offset, `chip.get_line_info(off)` → `li.used`, `li.consumer`,
    `li.name`;
  - lists USED lines with their consumer, counts free vs kernel-owned lines.
- Shows the text in a `yad --text-info` window with buttons:
  **Read Line**, **Set Output HIGH**, **Set Output LOW**, **Refresh**, **Close**.
- **Read Line / Set Output**: a `yad --form` asks for chip (`gpiochip0/1/2`) and
  line offset. Before requesting the line it re-checks `li.used` and
  **refuses if the line is owned by a kernel consumer** (prints
  `Refused: line N is owned by '...'`).
- Reading: requests the line as INPUT with consumer `gpio-manager`, reads
  `HIGH`/`LOW` and reports bias.
- Writing: requests the line as OUTPUT with the wanted value, sets it, reads it
  back and reports both value and read-back.
- Uses the libgpiod v2 API (`request_lines(consumer=..., config={offset:
  LineSettings(...)})`, `get_value`, `set_value`, `release`) — this is why the
  raspi-style v1 API calls do not work here.

Installed by `scripts/modernize.sh` together with:
`~/.local/share/applications/gpio-manager.desktop` (and `~/Desktop` copy) and a
"GPIO Manager (advanced)" entry in the Settings pipe menu.

Command-line alternatives: `gpiodetect`, `gpioinfo`, `gpioget`, `gpioset`.

---

## 3. CPU on MSM8916

| Item | Value |
|------|-------|
| SoC | Qualcomm MSM8916, **4x ARM Cortex-A53** (aarch64) |
| cpufreq policy | `policy0` (all 4 cores share one policy) |
| Scaling driver | `cpufreq-dt` / MSM8916 OPPs from DT |
| Max stock OPP | **998.4 MHz (998400 kHz)** |
| Typical min | 200 MHz |
| Governors | `performance`, `schedutil`, ... (`scaling_available_governors`) |
| Thermal | 46–52 °C under light desktop load |

Read the CPU state:

```bash
cat /proc/cpuinfo | grep -E 'processor|Hardware|model name' | head
cat /sys/devices/system/cpu/cpufreq/policy0/scaling_available_frequencies
cat /sys/devices/system/cpu/cpufreq/policy0/scaling_available_governors
cat /sys/devices/system/cpu/cpufreq/policy0/scaling_governor
cat /sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq
cat /sys/devices/system/cpu/cpufreq/policy0/cpuinfo_max_freq      # 998400
for z in /sys/class/thermal/thermal_zone*; do
  printf '%s=%sC\n' "$(basename "$z")" "$(( $(cat "$z/temp") / 1000 ))"
done
```

### 3.1 You cannot overclock by writing a frequency

The kernel exposes only the OPPs declared in the device tree. Testing
`userspace` governor + `echo 1200000 > scaling_setspeed` is **rejected/clamped**
— the frequency stays at the maximum stock OPP, **998400 kHz (998.4 MHz)**.
There is no 1.2 GHz OPP in the DT for this MSM8916 configuration.

> A real overclock requires **patching the device tree / kernel OPP table**
> (adding higher operating points with valid voltages and clock plans, plus
> stability/thermal validation) and rebuilding or overlaying the DTB. That has
> **not** been done. See FUTURE WORK below.

### 3.2 `cpu-perf.service` — performance governor at boot

`/etc/systemd/system/cpu-perf.service`:

```ini
[Unit]
Description=Pin MSM8916 CPU at max stock OPP (performance governor)
After=systemd-modules-load.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/sh -c 'echo performance > /sys/devices/system/cpu/cpufreq/policy0/scaling_governor'

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now cpu-perf.service
systemctl is-active cpu-perf.service     # active
```

This pins all four cores at the stock maximum (998.4 MHz) at every boot, rather
than waiting for `schedutil` to ramp up — a bit more responsive desktop at the
cost of idle power/temperature.

### 3.3 `cpu-mode` — runtime toggle

`scripts/cpu_mode.sh` installed as `/usr/local/bin/cpu-mode`:

```bash
sudo install -m 0755 scripts/cpu_mode.sh /usr/local/bin/cpu-mode
cpu-mode status         # Governor | Current | Max OPP
cpu-mode performance    # performance, 998.4 MHz max stock, all 4 cores
cpu-mode balanced       # schedutil, 200–998.4 MHz
```

(aliases: `perf`/`max` → performance, `schedutil`/`normal` → balanced.)

The Openbox **Settings** submenu has two entries calling it:

- `CPU: Performance (max stock)` → `cpu-mode performance`
- `CPU: Balanced (schedutil)` → `cpu-mode balanced`

Note `cpu-perf.service` re-applies `performance` only at boot; switching to
balanced at runtime survives until the next reboot (or until you re-run
`cpu-mode performance`).

---

## 4. FUTURE WORK (planned, not applied)

The following are ideas for later — **clearly not done**, do not assume any of
them are active on the device as documented here.

1. **Thermal / cooling**
   - The stick idles around **46–52 °C** with no heatsink in a plastic dongle.
   - Planned: passive cooling (small copper/aluminium heatsink or thermal pads on
     the SoC/RAM shield), optionally a tiny 5 V fan powered from USB; monitor
     `thermal_zone*/temp` under load and add a simple logging script.
2. **Power management experiments**
   - Try `schedutil`/`ondemand`-like tuning, `cpu-mode balanced` as default for
     24/7 use, measure idle temperature and battery/USB power draw.
   - Check whether unused cores can be hot-unplugged for idle savings and whether
     that is stable with the MSM8916 kernel (`/sys/devices/system/cpu/cpuN/online`).
3. **Real overclock (kernel/DT-level)**
   - Requires patching the MSM8916 OPP table / device tree (e.g. adding
     1.1–1.2 GHz OPPs with proper voltages/clock rates) and rebuilding the DTB or
     kernel — **not possible via sysfs**.
   - Must be validated with stress tests and temperature logging; risk of
     instability, data corruption or hardware damage. The stick may not tolerate
     it without the cooling above.
4. **Pre-requisite already done:** a **kernel-level backup was taken before any
   such experiments** — full live eMMC image + `/boot`, kernel config, DTB and
   system artifacts — so the device can be restored to this exact working state.
   See [docs/05-backup-and-recovery.md](05-backup-and-recovery.md).

Next: [docs/05-backup-and-recovery.md](05-backup-and-recovery.md).
