#!/usr/bin/env python3
"""TRACE Edge Appliance — setup web UI (served on the USB-gadget link, 10.55.0.1:80).

Single-file Flask app: live telemetry dashboard + WiFi join + device naming + signature
width/profile toggle (wired to config.SIG_BITS via /opt/trace/trace.env). Runs as root so it
can drive nmcli / set hostname / read sysfs. Designed for a constrained board — no build step,
inline HTML.
"""
import json, os, socket, subprocess, time
from flask import Flask, request, jsonify, redirect

ENV_FILE = "/opt/trace/trace.env"
app = Flask(__name__)


def sh(cmd, timeout=15):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except Exception as e:
        return f"(err: {e})"


def read_env():
    env = {"SIG_BITS": "512"}
    try:
        for line in open(ENV_FILE):
            line = line.strip()
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1); env[k] = v
    except FileNotFoundError:
        pass
    return env


def write_env(updates):
    env = read_env(); env.update(updates)
    os.makedirs(os.path.dirname(ENV_FILE), exist_ok=True)
    with open(ENV_FILE, "w") as f:
        for k, v in env.items():
            f.write(f"{k}={v}\n")


def telemetry():
    env = read_env()
    bits = int(env.get("SIG_BITS", "512"))
    try:
        temp = round(int(open("/sys/class/thermal/thermal_zone0/temp").read()) / 1000, 1)
    except Exception:
        temp = None
    mem = {}
    for line in open("/proc/meminfo"):
        p = line.split(":"); mem[p[0]] = int(p[1].strip().split()[0])
    gov = sh("cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor 2>/dev/null")
    freq = sh("cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq 2>/dev/null")
    load = open("/proc/loadavg").read().split()[:3]
    up = float(open("/proc/uptime").read().split()[0])
    usb_carrier = sh("cat /sys/class/net/usb0/carrier 2>/dev/null") == "1"
    wifi = sh("nmcli -t -f NAME,DEVICE,STATE con show --active 2>/dev/null | grep wlan0 | head -1")
    wifi_ssid = wifi.split(":")[0] if wifi else None
    wifi_ip = sh("ip -4 -br addr show wlan0 2>/dev/null | awk '{print $3}'")
    return {
        "name": socket.gethostname(),
        "sig_bits": bits, "sig_bytes": bits // 8, "sig_words": bits // 64,
        "profile": "visual_clip_512" if bits == 512 else "text_mpnet_768",
        "temp_c": temp,
        "mem_total_mb": round(mem.get("MemTotal", 0) / 1024),
        "mem_avail_mb": round(mem.get("MemAvailable", 0) / 1024),
        "governor": gov, "freq_mhz": int(freq) // 1000 if freq.isdigit() else None,
        "load": load, "uptime_s": int(up),
        "usb_host_connected": usb_carrier,
        "wifi_ssid": wifi_ssid, "wifi_ip": wifi_ip or None,
    }


PAGE = """<!doctype html><html><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>TRACE Edge Appliance</title><style>
:root{--bg:#0b0e14;--card:#151a23;--fg:#e6edf3;--mut:#8b949e;--acc:#39d3bb;--warn:#e3b341}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,sans-serif;background:var(--bg);color:var(--fg)}
header{padding:18px 22px;border-bottom:1px solid #222b38;display:flex;align-items:center;gap:12px}
header b{font-size:20px}header .dot{width:9px;height:9px;border-radius:50%;background:var(--acc)}
.wrap{max-width:760px;margin:0 auto;padding:18px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
.card{background:var(--card);border:1px solid #222b38;border-radius:12px;padding:14px}
.card h3{margin:0 0 6px;font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:var(--mut)}
.card .v{font-size:22px;font-weight:600}.card .s{color:var(--mut);font-size:13px}
section{margin-top:22px}h2{font-size:15px;color:var(--mut);text-transform:uppercase;letter-spacing:.06em}
input,select,button{font:inherit;padding:9px 11px;border-radius:9px;border:1px solid #2a3442;background:#0e131b;color:var(--fg)}
button{background:var(--acc);color:#04201c;border:0;font-weight:600;cursor:pointer}
button.alt{background:#222b38;color:var(--fg)}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:8px 0}
.toggle{display:inline-flex;border:1px solid #2a3442;border-radius:9px;overflow:hidden}
.toggle button{border-radius:0;background:#0e131b;color:var(--mut)}.toggle button.on{background:var(--acc);color:#04201c}
.net{display:flex;justify-content:space-between;padding:8px 10px;border:1px solid #222b38;border-radius:9px;margin:5px 0;cursor:pointer}
.net:hover{border-color:var(--acc)}#msg{color:var(--acc);min-height:20px}
</style></head><body>
<header><span class=dot></span><b>TRACE</b><span class=s style="color:var(--mut)">Edge Appliance · <span id=name></span></span></header>
<div class=wrap>
  <div class=grid id=cards></div>
  <section><h2>Signature width / profile</h2>
    <div class=row>Default <b>64&nbsp;B</b> (512-bit, CLIP visual) · 96&nbsp;B (768-bit, mpnet text, FPGA-golden)</div>
    <div class=row><div class=toggle id=wtog>
      <button data-bits=512 onclick=setW(512)>512-bit / 64 B</button>
      <button data-bits=768 onclick=setW(768)>768-bit / 96 B</button></div></div>
  </section>
  <section><h2>Device name</h2>
    <div class=row><input id=hn placeholder="trace-pi"><button onclick=setName()>Rename</button></div></section>
  <section><h2>WiFi</h2>
    <div class=row><button class=alt onclick=scan()>Scan networks</button><span id=wifinow class=s></span></div>
    <div id=nets></div>
    <div class=row><input id=ssid placeholder=SSID><input id=pw type=password placeholder=password>
      <button onclick=joinWifi()>Join</button></div></section>
  <div id=msg></div>
</div>
<script>
async function j(u,o){const r=await fetch(u,o);return r.json()}
function fmtUp(s){const h=Math.floor(s/3600),m=Math.floor(s%3600/60);return h+'h '+m+'m'}
async function tick(){const t=await j('/api/telemetry');
  name.textContent=t.name;document.title='TRACE · '+t.name;
  cards.innerHTML=[
   ['Signature',t.sig_bytes+' B',(t.sig_bits)+'-bit · '+t.profile],
   ['CPU temp',(t.temp_c??'–')+' °C',t.governor+' · '+(t.freq_mhz||'?')+' MHz'],
   ['RAM free',t.mem_avail_mb+' MB','of '+t.mem_total_mb+' MB'],
   ['Load',t.load[0],'1m avg · up '+fmtUp(t.uptime_s)],
   ['USB host',t.usb_host_connected?'connected':'—','gadget link'],
   ['WiFi',t.wifi_ssid||'not joined',t.wifi_ip||''],
  ].map(c=>`<div class=card><h3>${c[0]}</h3><div class=v>${c[1]}</div><div class=s>${c[2]}</div></div>`).join('');
  hn.placeholder=t.name;
  [...wtog.children].forEach(b=>b.classList.toggle('on',+b.dataset.bits===t.sig_bits));
}
async function setW(b){msg.textContent='setting width…';await j('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({sig_bits:b})});msg.textContent='Signature width set to '+b+'-bit.';tick()}
async function setName(){const v=hn.value.trim();if(!v)return;msg.textContent='renaming…';const r=await j('/api/settings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({hostname:v})});msg.textContent=r.msg||'renamed (reboot to fully apply).';tick()}
async function scan(){msg.textContent='scanning…';const r=await j('/api/wifi/scan');nets.innerHTML=r.networks.map(n=>`<div class=net onclick="ssid.value='${n.ssid.replace(/'/g,"")}'"><span>${n.ssid||'(hidden)'}</span><span class=s>${n.signal}%</span></div>`).join('');msg.textContent=r.networks.length+' networks.'}
async function joinWifi(){msg.textContent='joining '+ssid.value+'…';const r=await j('/api/wifi/connect',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({ssid:ssid.value,password:pw.value})});msg.textContent=r.msg}
tick();setInterval(tick,2500);
</script></body></html>"""


@app.route("/")
def index():
    return PAGE


@app.route("/api/telemetry")
def api_telemetry():
    return jsonify(telemetry())


@app.route("/api/wifi/scan")
def api_wifi_scan():
    sh("nmcli dev wifi rescan 2>/dev/null", timeout=8)
    out = sh("nmcli -t -f SSID,SIGNAL dev wifi list 2>/dev/null")
    seen, nets = set(), []
    for line in out.splitlines():
        parts = line.rsplit(":", 1)
        if len(parts) == 2 and parts[0] and parts[0] not in seen:
            seen.add(parts[0]); nets.append({"ssid": parts[0], "signal": parts[1]})
    nets.sort(key=lambda n: -int(n["signal"] or 0))
    return jsonify(networks=nets[:20])


@app.route("/api/wifi/connect", methods=["POST"])
def api_wifi_connect():
    d = request.get_json(force=True)
    ssid, pw = d.get("ssid", ""), d.get("password", "")
    if not ssid:
        return jsonify(msg="SSID required")
    cmd = f'nmcli dev wifi connect {json.dumps(ssid)} password {json.dumps(pw)}' if pw else f'nmcli dev wifi connect {json.dumps(ssid)}'
    out = sh(cmd, timeout=30)
    ok = "successfully" in out.lower()
    return jsonify(msg=("Joined " + ssid) if ok else ("Failed: " + out[:160]))


@app.route("/api/settings", methods=["POST"])
def api_settings():
    d = request.get_json(force=True); msgs = []
    if "sig_bits" in d and int(d["sig_bits"]) in (512, 768):
        write_env({"SIG_BITS": str(int(d["sig_bits"]))}); msgs.append("width saved")
    if d.get("hostname"):
        hn = "".join(c for c in d["hostname"] if c.isalnum() or c == "-")[:32]
        sh(f"sudo hostnamectl set-hostname {json.dumps(hn)}"); msgs.append(f"hostname={hn} (reboot to fully apply)")
    return jsonify(msg="; ".join(msgs) or "no change")


# captive-portal catch-all -> setup page
@app.route("/<path:_p>")
def catch_all(_p):
    return redirect("/", code=302)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=80)
