# TRACE uConsole demo — constrained-host Qdrant, accelerated by a plug-in Pi Zero

A self-contained, **offline** demo: the **ClockworkPi uConsole (CM4)** runs a real
**Qdrant database** + an interactive **benchmark console**; the **Pi Zero 2 W**
plugs in over USB as a **TRACE co-processor** that also **shares its internet** and
**triggers setup automatically**.

```
   ┌──────────────────────────┐         USB          ┌───────────────────────────┐
   │  Pi Zero 2 W             │  CDC-NCM 10.55.0.1   │  uConsole (CM4, 4 GB)     │
   │  • TRACE co-processor    │◀────────────────────▶│  • Qdrant  (the main DB)  │
   │    (binary Hamming :9999)│   internet (NAT)     │  • trace_console (tty1)   │
   │  • internet gateway (WiFi)│   + DHCP + DNS       │  • provisions on plug-in  │
   │  • index ingest   :9998  │                      │                           │
   └──────────────────────────┘                      └───────────────────────────┘
```

## The flow (plug in → it just works)
1. uConsole boots offline; tty1 shows *"plug in the Pi Zero co-processor to begin."*
2. **Plug the Pi Zero into the uConsole (USB).** The Pi:
   - hands the uConsole a `10.55.0.x` lease + **default route + DNS** (internet via the Pi's WiFi),
   - is detected by a **udev** rule (fixed NCM MAC `4a:61:64:55:53:42`) → starts provisioning.
3. **Provisioning** (`provision.sh`, online via the Pi): installs Docker + Qdrant + numpy,
   runs Qdrant, builds the **50K "main DB"** collection.
4. The **console** auto-launches on tty1. Pick **Quick setup & benchmark**:
   - the **host builds** the compact 4.8 MB binary index from the DB and **pushes it to the Pi**
     (default; toggle to Pi-side in Settings),
   - the **benchmark** runs: **Qdrant HNSW (host)** vs **TRACE co-processor** — latency, recall,
     and footprint (**4.8 MB vs ~153 MB**, 32×).
5. **Manual query** lets you type an item id / random probe and see both engines' neighbours live.

Everything after the first provisioning is **offline**.

## View it remotely — the web control portal (no display needed)
The uConsole also runs a **web portal** (`trace_portal.py`, `:8080`); the Pi Zero **port-forwards it
to your LAN**, so from any phone/laptop on the same WiFi you open:

> **http://trace-pi.local:8080**  (or `http://<pi-ip>:8080`, e.g. `http://192.168.1.90:8080`)

The dashboard shows live **status**, the **32× footprint** headline (4.8 MB vs ~153 MB), a one-click
**benchmark** (Qdrant vs TRACE, latency + recall bars), **manual query** (item id / random → side-by-side
neighbours), and **settings** (host/Pi build toggle, oversample n). This is the recommended way to view
the metrics — it sidesteps the uConsole DSI panel entirely. (Path: PC → Pi `:8080` → uConsole `10.55.0.2:8080`.)

## Staging the SD (one-time, on the PC)
With the uConsole SD's **`system-boot`** (FAT) partition mounted on the PC:
```bash
rpi_provision/uconsole/stage_sd.sh /e            # /e = the system-boot drive in Git Bash
rpi_provision/uconsole/stage_sd.sh /e --display  # also append uConsole panel lines (see below)
```
This copies the payload to `<BOOT>/trace/`, installs the **offline** `user-data`, and bumps the
cloud-init `instance-id` so it fully re-runs. Eject → insert into the uConsole → boot → plug in the Pi.

## Components
| Where | File | Role |
|---|---|---|
| Pi Zero | `onboarding/net/trace-natshare.*` | share WiFi internet over USB (NAT) + gateway DHCP |
| Pi Zero | `onboarding/coarse/pi_coarse_server.py` | Hamming search `:9999` + live-index ingest `:9998` |
| Pi/host | `onboarding/coarse/trace_index_builder.py` | scroll DB → sign-pack → push index (host or Pi) |
| uConsole | `uconsole/build_collection.py` | build the 50K Qdrant "main DB" |
| uConsole | `uconsole/trace_console.py` | the on-screen popup: setup · benchmark · manual query · status · settings |
| uConsole | `uconsole/trace_portal.py` | web control portal (`:8080`) — remote view/control, Pi-forwarded |
| uConsole | `uconsole/deploy/*` | provision.sh, systemd service, udev rule, networkd DHCP, getty autologin, tty1 launcher |
| uConsole | `uconsole/cloud-init/user-data` | offline first-boot staging |
| uConsole | `uconsole/stage_sd.sh` | copy payload + cloud-init onto the SD |

## Where the index is built (host vs Pi)
Set in the console **Settings** (default **host**): the same `trace_index_builder.py` runs either on
the uConsole (packs & pushes — fast) or on the Pi (scrolls the DB itself — the pure co-processor
story, memory-lean paging). Validated host path: 50K → 4.8 MB → Pi hot-swap → correct point IDs,
recall on par with Qdrant.

## Triggers (both, per design)
- **udev (primary):** the co-processor's fixed NCM MAC appears → `trace-provision.service`.
- **boot retry:** the provision service also runs at boot and waits for internet.
- **HID (fallback):** the Pi's HID "ducky" can type a console command to kick provisioning if udev
  doesn't fire (the udev + boot-retry paths are the reliable ones).

## Display
**You don't need the uConsole's screen** — use the **web portal** above to view everything remotely.
If you do want the built-in DSI panel, it needs ClockworkPi's kernel + overlay (not in stock Ubuntu);
use **HDMI** (the console is plain-TTY) or ClockworkPi's official image. See `display/DISPLAY_NOTES.md`.
Default staging does **not** touch `config.txt`.

## Troubleshooting
- *No internet on the uConsole* → confirm the Pi: `systemctl is-active trace-natshare` and
  `iptables -t nat -S POSTROUTING | grep MASQUERADE`.
- *Console says co-processor not detected* → check the Pi's `trace-coarse` and that the uConsole got
  a `10.55.0.x` lease (`ip a`); the networkd match is the gadget MAC.
- *Provisioning stuck* → `journalctl -u trace-provision` / `cat /var/log/trace-provision.log`.
- *Headless* → SSH in and run `python3 /opt/trace/uconsole/trace_console.py`.
