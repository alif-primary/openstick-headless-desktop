#!/usr/bin/env bash
# cpu-mode: balanced (schedutil) or performance (pin 998.4MHz max stock OPP)
case "${1:-}" in
  performance|perf|max)
    echo performance | sudo tee /sys/devices/system/cpu/cpufreq/policy0/scaling_governor >/dev/null
    echo "CPU mode: PERFORMANCE (998.4 MHz max stock, all 4 cores)"
    ;;
  balanced|schedutil|normal)
    echo schedutil | sudo tee /sys/devices/system/cpu/cpufreq/policy0/scaling_governor >/dev/null
    echo "CPU mode: BALANCED (schedutil, 200-998.4 MHz)"
    ;;
  status|"")
    printf "Governor: %s | Current: %s kHz | Max OPP: %s kHz\n" \
      "$(cat /sys/devices/system/cpu/cpufreq/policy0/scaling_governor)" \
      "$(cat /sys/devices/system/cpu/cpufreq/policy0/scaling_cur_freq)" \
      "$(cat /sys/devices/system/cpu/cpufreq/policy0/cpuinfo_max_freq)"
    ;;
  *) echo "Usage: cpu-mode [performance|balanced|status]" >&2; exit 1 ;;
esac
