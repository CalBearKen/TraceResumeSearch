# uConsole built-in display — honest status & options

**Bottom line:** the uConsole's 5" DSI panel needs **ClockworkPi's patched kernel
+ the `clockworkpi-uconsole-cm4` device-tree overlay**. Stock Ubuntu/RPiOS has
neither, so editing `config.txt` alone will **not** light the panel — and swapping
the kernel risks the boot, which we're avoiding by default. The TRACE console is
plain-TTY, so it renders on **whatever console is attached**; pick an option:

### Option A — HDMI (reliable, zero risk) — recommended for the demo
Plug a micro-HDMI display into the CM4. The autologin console (tty1) and the TRACE
popup appear there immediately. Nothing else to do.

### Option B — ClockworkPi's official uConsole image as the base (best native display)
Flash ClockworkPi's official uConsole-CM4 image (display works out of the box),
then layer our payload on top:
- copy `rpi_provision/uconsole/` to `/opt/trace/uconsole/` and
  `rpi_provision/onboarding/coarse/` to `/opt/trace/coarse/`,
- install the files in `deploy/` (service, udev rule, networkd, getty override,
  profile.d launcher) to the same paths the cloud-init `runcmd` uses,
- `systemctl enable trace-provision systemd-networkd`.
The panel is driven by their kernel; our benchmark/console run unchanged.

### Option C — add ClockworkPi's kernel to the current Ubuntu image (works, but riskier)
With internet (the Pi Zero supplies it), install ClockworkPi's kernel + overlay
from their repository, then add the lines in `config_txt_additions.txt`. This is a
kernel swap — **back up the SD first and keep an HDMI cable handy.** Follow
ClockworkPi's current guide for the exact repo/package names (they change):
- ClockworkPi uConsole wiki: https://github.com/clockworkpi/uConsole/wiki
- "Configure your own OS for uConsole-CM4": forum.clockworkpi.com

`stage_sd.sh` only appends `config_txt_additions.txt` when you pass `--display`,
so default staging never alters `config.txt`.

> The metrics are also viewable headlessly: SSH to the uConsole and run
> `python3 /opt/trace/uconsole/trace_console.py`, or read them over the network —
> so the demo never depends on the DSI panel.
