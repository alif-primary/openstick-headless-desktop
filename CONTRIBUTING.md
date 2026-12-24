# Contributing to OpenStick Headless Web Desktop

Thanks for being interested! This project is a hand-built, documented setup for running a
lightweight Linux desktop on a 317 MiB RAM Qualcomm MSM8916 USB dongle. Contributions that
make it more reliable, more reproducible or easier to follow are very welcome.

## Reporting issues

When opening an issue, please include:

- **Device details** — stick variant/board (e.g. HMUF02-V05), whether it is the same UZ801-class
  hardware or a different MSM8916 dongle, and installed OS/kernel version.
- **What you tried** — the guide/command or script you ran and the exact step where it failed.
- **Expected vs actual behavior** — include the full error message and the return code.
- **Sanitized logs** — output from `dmesg`, `journalctl -b`, `systemctl status`, `nmcli` or
  `mmcli`. Redact everything private first!

Never paste any of the following into an issue, PR, screenshot or log:

- IMEI, serial numbers, IMSI/ICCID or SIM identifiers
- Real SSIDs, Wi-Fi passwords, VNC passwords, SSH passwords or keys
- Public/private IP addresses or MAC addresses you consider sensitive
- Personal file paths or usernames

Use placeholders such as `[YOUR_HOME_SSID]`, `[YOUR_VNC_PASSWORD]`,
`[YOUR_USER_PASSWORD]`, `[STICK_LAN_IP]`, `[HOST_USB_IP]` and `[YOUR_GITHUB_USER]`.

## Testing on MSM8916 boards

Hardware testing is the most valuable contribution. If you can test on real hardware:

- Note whether your board matches the documented OpenStick/HMUF02 layout or is a different
  MSM8916 device.
- Mention which guides/steps you verified and which kernel/device tree you used.
- Report thermal readings, memory behavior and whether services survive a reboot.
- If something breaks boot, describe the minimal reproducible change and how you recovered
  (EDL backup/restore or `docs/05-backup-and-recovery.md`).

## Sharing board support and APN notes

Board variants and carrier notes are welcome:

- **Board support** — pin differences, LED mappings, Wi-Fi/eMMC quirks, USB gadget behavior,
  or alternate DTB/kernel builds.
- **APN / LTE notes** — carrier name and APN settings (no SIM identifiers or phone numbers),
  whether end-to-end LTE data worked, and any ModemManager/NetworkManager settings needed.
  Remember: the current setup was tested without a SIM, so real-SIM reports are especially
  useful.

Please add enough detail for someone else to reproduce it, without including credentials.

## Pull request workflow

1. Fork the repository and create a topic branch from the default branch.
2. Keep changes focused and small; update the relevant guide in `docs/` and `README.md` if
   behavior, commands or requirements change.
3. Keep text files UTF-8 **without BOM** and with **LF** line endings. Scripts should remain
   ASCII/UTF-8 safe and executable where appropriate.
4. Run what checks you can before opening the PR (for example `python -m py_compile` on Python
   files, `bash -n` on shell scripts, or a syntax check on any C/C++ change).
5. Do **not** commit backups, disk images or large binaries (`*.raw.gz`, `*.bin`,
   `artifacts.tar.gz`, or extracted contents of `backup-artifacts/`). Only
   `backup-artifacts/README.md` belongs in Git.
6. Double-check your diff and screenshots for secrets or personal identifiers.
7. Open the PR with a clear summary of what changed, how it was tested (especially on real
   hardware) and any known limitations.

## License

By contributing, you agree that your contributions are licensed under the
[MIT License](LICENSE).
