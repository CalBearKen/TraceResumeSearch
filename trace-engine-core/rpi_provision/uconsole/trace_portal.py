#!/usr/bin/env python3
"""TRACE web control portal — view & drive the demo remotely (no DSI panel needed).

Runs on the uConsole; the Pi Zero port-forwards it to your LAN, so you open
http://trace-pi.local:8080 (or http://<pi-ip>:8080) from any phone/laptop.
Reuses trace_console's logic. Stdlib http.server + numpy only.

  PORTAL_PORT  default 8080
"""
import json, os, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, "/opt/trace/uconsole")
import trace_console as tc

CFG = tc.load_cfg()
LOCK = threading.Lock()
PORT = int(os.environ.get("PORTAL_PORT", "8080"))


def status_payload():
    up = tc.qdrant_up(CFG); n = tc.collection_count(CFG) if up else None
    return {
        "device": tc.device_info(),
        "qdrant": {"up": up, "points": n, "footprint_mb": (n * 768 * 4 // 10**6) if n else None},
        "coproc": {"up": tc.pi_status(CFG), "host": CFG["pi_host"]},
        "cfg": {"build_side": CFG["build_side"], "n_over": CFG["n_over"], "collection": CFG["collection"]},
    }


HTML = r"""<!doctype html><html lang=en><head><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>TRACE control portal</title>
<style>
:root{--bg:#0d1117;--card:#161b22;--line:#21262d;--fg:#e6edf3;--dim:#8b949e;
--cy:#39d0d8;--gr:#3fb950;--re:#f85149;--mg:#bc8cff;--ye:#d29922}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);
font:15px/1.5 ui-monospace,Menlo,Consolas,monospace}
.wrap{max-width:920px;margin:0 auto;padding:18px}
h1{font-size:20px;margin:0;letter-spacing:.5px}.mg{color:var(--mg)}
.sub{color:var(--dim);font-size:13px;margin-top:2px}
.row{display:flex;flex-wrap:wrap;gap:14px}.col{flex:1 1 320px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;margin:14px 0}
.card h2{font-size:13px;text-transform:uppercase;letter-spacing:1px;color:var(--dim);margin:0 0 12px}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px;vertical-align:middle}
.ok{background:var(--gr)}.bad{background:var(--re)}.pend{background:var(--ye)}
button{background:#21262d;color:var(--fg);border:1px solid #30363d;border-radius:8px;
padding:9px 14px;font:inherit;cursor:pointer}button:hover{border-color:var(--cy)}
button.go{background:var(--cy);color:#04222a;border:0;font-weight:700}
button.sel{background:var(--mg);color:#1a0a2e;border:0;font-weight:700}
input{background:#0d1117;color:var(--fg);border:1px solid #30363d;border-radius:8px;padding:8px;font:inherit;width:120px}
.kv{display:flex;justify-content:space-between;border-bottom:1px solid var(--line);padding:6px 0}
.kv:last-child{border:0}.kv b{color:var(--fg)}.kv span{color:var(--dim)}
.bar{height:14px;background:#0d1117;border-radius:7px;overflow:hidden;border:1px solid var(--line)}
.bar>i{display:block;height:100%}
.big{font-size:30px;font-weight:800;letter-spacing:.5px}
table{width:100%;border-collapse:collapse;font-size:13px}td,th{padding:5px 7px;text-align:left}
th{color:var(--dim);font-weight:600;border-bottom:1px solid var(--line)}
tr.diff td{color:var(--ye)}.muted{color:var(--dim)}.gr{color:var(--gr)}.cy{color:var(--cy)}
.spin{color:var(--ye)}
</style></head><body><div class=wrap>
<h1><span class=mg>TRACE</span> control portal</h1>
<div class=sub id=hostline>connecting…</div>

<div class=card><h2>status</h2><div id=status>…</div></div>

<div class=card><h2>footprint — the headline</h2>
<div class=row><div class=col>
<div class=muted>TRACE binary index (on the $15 Pi)</div>
<div class="big gr" id=fp_small>4.8 MB</div>
<div class=bar><i style="width:6%;background:var(--gr)"></i></div>
</div><div class=col>
<div class=muted>float vectors (in Qdrant)</div>
<div class="big" id=fp_big>… MB</div>
<div class=bar><i id=fp_bigbar style="width:100%;background:var(--mg)"></i></div>
</div></div>
<div class=sub id=fp_ratio>same memory, <b class=cy>32× smaller</b></div></div>

<div class=card><h2>benchmark — Qdrant (host) vs TRACE co-processor</h2>
<button class=go onclick=runBench()>Run benchmark</button> <span id=bspin class=spin></span>
<div id=bench></div></div>

<div class=card><h2>manual query — find nearest neighbours</h2>
<input id=q placeholder="item id or 'r'"> <button onclick=runQuery()>Search</button>
<span id=qspin class=spin></span><div id=query></div></div>

<div class=card><h2>settings</h2>
<div class=kv><span>build index on</span><b>
<button id=bs_host onclick="setBuild('host')">host</button>
<button id=bs_pi onclick="setBuild('pi')">Pi Zero</button></b></div>
<div class=kv><span>oversample n</span><b>
<input id=nover type=number> <button onclick=setN()>set</button></b></div>
</div>
<div class=sub>auto-refresh every 5s · <span id=clock></span></div>
</div>
<script>
const $=s=>document.querySelector(s);
async function api(p,m,b){const o={method:m||'GET'};if(b){o.headers={'Content-Type':'application/json'};o.body=JSON.stringify(b)}
const r=await fetch(p,o);return r.json()}
function dot(ok){return `<span class="dot ${ok?'ok':'bad'}"></span>`}
async function refresh(){try{const s=await api('/api/status');
$('#hostline').innerHTML=`host: <b>${s.device.model||'?'}</b> · ${s.device.cores} cores · ${s.device.ram} &nbsp; | &nbsp; collection: ${s.cfg.collection}`;
$('#status').innerHTML=
`<div class=kv><span>Qdrant DB</span><b>${dot(s.qdrant.up)}${s.qdrant.up?(s.qdrant.points?.toLocaleString()+' pts':'up'):'down'}</b></div>`+
`<div class=kv><span>co-processor</span><b>${dot(s.coproc.up)}${s.coproc.up?'connected '+s.coproc.host:'not detected'}</b></div>`+
`<div class=kv><span>index build</span><b>${s.cfg.build_side}</b></div>`+
`<div class=kv><span>oversample n</span><b>${s.cfg.n_over}</b></div>`;
if(s.qdrant.footprint_mb){$('#fp_big').textContent=s.qdrant.footprint_mb+' MB';
$('#fp_small').textContent='4.8 MB';
$('#fp_ratio').innerHTML='same memory, <b class=cy>'+Math.round(s.qdrant.footprint_mb/4.8)+'× smaller</b>';
$('#fp_bigbar').style.width='100%';}
$('#bs_host').className=s.cfg.build_side=='host'?'sel':'';
$('#bs_pi').className=s.cfg.build_side=='pi'?'sel':'';
$('#nover').value=s.cfg.n_over;$('#clock').textContent=new Date().toLocaleTimeString();
}catch(e){$('#hostline').textContent='portal unreachable: '+e}}
function lbar(ms,max){const w=Math.max(2,Math.min(100,100*ms/max));return `<div class=bar><i style="width:${w}%;background:var(--cy)"></i></div>`}
async function runBench(){$('#bspin').textContent='running…';$('#bench').innerHTML='';
try{const r=await api('/api/benchmark','POST',{nq:60});const mx=Math.max(r.baseline.ms,r.accel.ms);
$('#bench').innerHTML=
`<div class=row style=margin-top:12px>
<div class=col><div class=muted>baseline · Qdrant HNSW</div>
<div class=big>${r.baseline.ms.toFixed(1)} ms</div>${lbar(r.baseline.ms,mx)}
<div class=sub>recall@${r.k} ${r.baseline.recall.toFixed(3)} · ${r.baseline.footprint_mb} MB float</div></div>
<div class=col><div class="muted">TRACE co-processor</div>
<div class="big gr">${r.accel.ms.toFixed(1)} ms</div>${lbar(r.accel.ms,mx)}
<div class=sub>recall@${r.k} ${r.accel.recall.toFixed(3)} · 4.8 MB · Pi ${r.accel.pi_ms.toFixed(1)} ms @ ~2W</div></div>
</div><div class=sub style=margin-top:10px>oversample n=${r.n_over} · ${r.speedup>=1?'<b class=gr>co-processor '+r.speedup.toFixed(2)+'× faster</b>':'host faster here ('+r.speedup.toFixed(2)+'×) — the win grows as the host weakens / DB grows'}</div>`;
}catch(e){$('#bench').innerHTML='<div class=sub>error: '+e+'</div>'}$('#bspin').textContent=''}
async function runQuery(){const spec=$('#q').value||'r';$('#qspin').textContent='…';$('#query').innerHTML='';
try{const r=await api('/api/query','POST',{spec});let rows='';
for(let i=0;i<r.k;i++){const b=r.baseline[i]||{},a=r.accel[i]||{};
const d=b.id!==a.id?' class=diff':'';
rows+=`<tr${d}><td>${i+1}</td><td>#${b.id} <span class=muted>${(b.score||0).toFixed(3)}</span></td><td>#${a.id} <span class=muted>${(a.score||0).toFixed(3)}</span></td></tr>`}
$('#query').innerHTML=`<div class=sub style=margin:8px0>query: <b>${r.label}</b></div>
<table><tr><th>#</th><th>Qdrant HNSW</th><th>TRACE co-processor</th></tr>${rows}</table>
<div class=sub style=margin-top:8px>Qdrant ${r.base_ms.toFixed(1)} ms · co-processor ${r.accel_ms.toFixed(1)} ms (Pi ${r.pi_ms.toFixed(1)} ms) · ${r.agree}/${r.k} agree</div>`;
}catch(e){$('#query').innerHTML='<div class=sub>error: '+e+'</div>'}$('#qspin').textContent=''}
async function setBuild(s){await api('/api/settings','POST',{build_side:s});refresh()}
async function setN(){await api('/api/settings','POST',{n_over:$('#nover').value});refresh()}
refresh();setInterval(refresh,5000);
</script></body></html>"""


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, HTML, "text/html; charset=utf-8")
        elif self.path == "/api/status":
            try:
                self._send(200, json.dumps(status_payload()))
            except Exception as e:
                self._send(500, json.dumps({"error": str(e)}))
        else:
            self._send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        ln = int(self.headers.get("Content-Length", 0) or 0)
        try:
            data = json.loads(self.rfile.read(ln) or b"{}") if ln else {}
        except Exception:
            data = {}
        try:
            if self.path == "/api/benchmark":
                with LOCK:
                    self._send(200, json.dumps(tc.bench_run(CFG, int(data.get("nq", 60)))))
            elif self.path == "/api/query":
                with LOCK:
                    self._send(200, json.dumps(tc.query_run(CFG, data.get("spec", "r"))))
            elif self.path == "/api/build":
                with LOCK:
                    ok = tc.build_index(CFG)
                self._send(200, json.dumps({"ok": bool(ok)}))
            elif self.path == "/api/settings":
                if data.get("build_side") in ("host", "pi"):
                    CFG["build_side"] = data["build_side"]
                if "n_over" in data:
                    try:
                        CFG["n_over"] = int(data["n_over"])
                    except Exception:
                        pass
                tc.save_cfg(CFG)
                self._send(200, json.dumps({"ok": True}))
            else:
                self._send(404, json.dumps({"error": "not found"}))
        except Exception as e:
            self._send(500, json.dumps({"error": str(e)}))


def main():
    print(f"[portal] http://0.0.0.0:{PORT}  (Qdrant {CFG['qdrant_url']}, co-proc {CFG['pi_host']}:{CFG['pi_qport']})", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()


if __name__ == "__main__":
    main()
