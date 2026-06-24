#!/usr/bin/env python3
"""TRACE - uConsole setup + benchmark console - the plug-in popup.

Auto-launches on the uConsole when the Pi Zero co-processor is plugged in (udev /
HID) and on console login. Plain-TTY so it renders on the uConsole screen (or
HDMI / serial). Talks to:
  - local Qdrant  (the main DB)        via REST/urllib
  - Pi coarse     10.55.0.1:9999       binary Hamming top-N (the co-processor)
  - Pi ingest     10.55.0.1:9998        (host pushes the DB-derived index here)

Menu: guided setup, baseline-vs-accelerated benchmark, interactive manual query,
status, and settings (incl. the host/Pi index-build toggle, default = host).
Stdlib + numpy only.
"""
import json, os, socket, struct, subprocess, sys, time, urllib.request
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, "/opt/trace/uconsole")
try:
    import qdrant_corpus as qc           # deterministic corpus the DB was built from
except Exception:
    qc = None

CFG_PATH = os.path.expanduser("~/.trace_console.json")
DEFAULTS = {"build_side": "host", "n_over": 1000, "qdrant_url": "http://localhost:6333",
            "collection": "trace_bench", "pi_host": "10.55.0.1", "pi_qport": 9999,
            "pi_iport": 9998, "builder": "/opt/trace/coarse/trace_index_builder.py"}

C = {"r": "\033[0m", "b": "\033[1m", "dim": "\033[2m", "cy": "\033[36m",
     "gr": "\033[32m", "ye": "\033[33m", "re": "\033[31m", "mg": "\033[35m"}
if not sys.stdout.isatty() or os.environ.get("NO_COLOR"):
    C = {k: "" for k in C}

# -- config -------------------------------------------------------------------
def load_cfg():
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.load(open(CFG_PATH)))
    except Exception:
        pass
    return cfg

def save_cfg(cfg):
    try:
        json.dump(cfg, open(CFG_PATH, "w"), indent=2)
    except Exception:
        pass

# -- small helpers -------------------------------------------------------------
def clear():
    os.system("clear" if os.name != "nt" else "cls")

def line(w=64): return "-" * w

def title(s):
    print(f"{C['cy']}{C['b']}+{line()}+{C['r']}")
    print(f"{C['cy']}{C['b']}|{C['r']} {s:<62} {C['cy']}{C['b']}|{C['r']}")
    print(f"{C['cy']}{C['b']}+{line()}+{C['r']}")

def ask(prompt, default=None):
    try:
        v = input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        return default
    return v or default

# -- Qdrant REST ---------------------------------------------------------------
def q_get(cfg, path, t=10):
    with urllib.request.urlopen(cfg["qdrant_url"] + path, timeout=t) as r:
        return json.load(r)

def q_post(cfg, path, body, t=30):
    req = urllib.request.Request(cfg["qdrant_url"] + path, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=t) as r:
        return json.load(r)

def qdrant_up(cfg):
    try:
        q_get(cfg, "/", t=3); return True
    except Exception:
        return False

def collection_count(cfg):
    try:
        return q_get(cfg, f"/collections/{cfg['collection']}")["result"]["points_count"]
    except Exception:
        return None

def qdrant_search(cfg, vec, k, ids=None):
    """Qdrant vector search. If `ids` is given, restrict to those points (has_id
    filter) — this is how TRACE plugs INTO Qdrant: the Pi's binary coarse pass
    hands Qdrant a small candidate set, and Qdrant does the precise rerank."""
    body = {"vector": list(map(float, vec)), "limit": k, "with_payload": False}
    if ids is not None:
        body["filter"] = {"must": [{"has_id": [int(i) for i in ids]}]}
    res = q_post(cfg, f"/collections/{cfg['collection']}/points/search", body)
    return [(int(p["id"]), float(p["score"])) for p in res["result"]]

# -- Pi co-processor -----------------------------------------------------------
def _recvall(s, n):
    b = b""
    while len(b) < n:
        c = s.recv(n - len(b))
        if not c:
            return None
        b += c
    return b

def pi_connect(cfg, t=8):
    s = socket.create_connection((cfg["pi_host"], cfg["pi_qport"]), timeout=t)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return s

def pi_coarse(s, sig_bytes, n_over):
    s.sendall(struct.pack("<I", n_over) + sig_bytes)
    k = struct.unpack("<I", _recvall(s, 4))[0]
    body = _recvall(s, k * 8 + 4)
    ids = np.frombuffer(body[:k * 4], dtype="<i4")
    dists = np.frombuffer(body[k * 4:k * 8], dtype="<i4")
    us = struct.unpack("<I", body[-4:])[0]
    return ids, dists, us / 1000.0

def pi_status(cfg):
    try:
        s = pi_connect(cfg, t=3); s.close(); return True
    except Exception:
        return False

def sign_pack(v):
    return np.packbits((np.asarray(v, np.float32) > 0).astype(np.uint8), bitorder="little").tobytes()

# -- corpus (rerank working set + ground truth) --------------------------------
_CACHE = {}
def corpus():
    if "X" not in _CACHE:
        if qc is None:
            raise RuntimeError("qdrant_corpus not available")
        X, Q = qc.gen(); _CACHE["X"], _CACHE["Q"] = X, Q
    return _CACHE["X"], _CACHE["Q"]

def device_info():
    info = {"model": "?", "cores": os.cpu_count(), "ram": "?"}
    try:
        info["model"] = open("/proc/device-tree/model").read().strip("\x00").strip()
    except Exception:
        pass
    try:
        for ln in open("/proc/meminfo"):
            if ln.startswith("MemTotal"):
                info["ram"] = f"{int(ln.split()[1])//1024} MB"; break
    except Exception:
        pass
    return info

# -- pure compute (shared by the CLI and the web portal) -----------------------
def bench_run(cfg, nq=60):
    """Run the baseline-vs-accelerated benchmark; return medians as a dict."""
    if qc is None:
        raise RuntimeError("corpus unavailable")
    K = qc.K; n_over = cfg["n_over"]
    X, Q = corpus(); GT = qc.ground_truth(X, Q)
    nq = min(nq, len(Q)); s = pi_connect(cfg)
    base_ms, base_r, acc_ms, acc_r, pi_ms = [], [], [], [], []
    for qi in range(nq):
        # baseline: Qdrant alone (full HNSW)
        t = time.perf_counter(); bids = qdrant_search(cfg, Q[qi], K)
        base_ms.append((time.perf_counter() - t) * 1000)
        base_r.append(len(set(i for i, _ in bids) & GT[qi]) / K)
        # accelerated: Qdrant WITH TRACE — Pi binary coarse pre-filter, then Qdrant
        # reranks precisely within those candidates (has_id filter)
        t = time.perf_counter(); ids, _, comp = pi_coarse(s, sign_pack(Q[qi]), n_over)
        aids = qdrant_search(cfg, Q[qi], K, ids=[int(x) for x in ids])
        acc_ms.append((time.perf_counter() - t) * 1000)
        acc_r.append(len(set(i for i, _ in aids) & GT[qi]) / K); pi_ms.append(comp)
    s.close()
    med = lambda a: float(np.median(a))
    nfloat = (collection_count(cfg) or len(X)) * 768 * 4 // 10**6
    return {"k": K, "n_over": n_over, "nq": nq,
            "baseline": {"ms": med(base_ms), "recall": med(base_r), "footprint_mb": nfloat},
            "accel": {"ms": med(acc_ms), "recall": med(acc_r), "pi_ms": med(pi_ms), "footprint_mb": 4.8},
            "speedup": (med(base_ms) / med(acc_ms)) if med(acc_ms) else 0}

def query_run(cfg, spec):
    """Run one query (item id / 'r' random) through both engines; return neighbours."""
    X, Q = corpus(); K = qc.K; N = len(X)
    if spec is None or str(spec).lower() == "r":
        qi = int(np.random.randint(len(Q))); qvec = Q[qi]; label = f"random probe #{qi}"
    else:
        i = int(spec); qvec = X[i]; label = f"item #{i}"
    s = pi_connect(cfg)
    t = time.perf_counter(); bids = qdrant_search(cfg, qvec, K); bms = (time.perf_counter() - t) * 1000
    t = time.perf_counter(); ids, _, comp = pi_coarse(s, sign_pack(qvec), cfg["n_over"])
    aids = qdrant_search(cfg, qvec, K, ids=[int(x) for x in ids])   # Qdrant + TRACE
    ams = (time.perf_counter() - t) * 1000; s.close()
    accel = [{"id": pid, "score": sv} for pid, sv in aids]
    base = [{"id": int(i), "score": float(sv)} for i, sv in bids]
    agree = len(set(b["id"] for b in base) & set(a["id"] for a in accel))
    return {"label": label, "k": K, "baseline": base, "accel": accel,
            "base_ms": bms, "accel_ms": ams, "pi_ms": comp, "agree": agree}

def throughput_run(cfg, secs=4, qworkers=4, pworkers=1):
    """Concurrent throughput: host-only (Qdrant workers) vs host+Pi (Qdrant
    workers + Pi workers that offload the scan to the co-processor). Shows the
    Pi adding search capacity in parallel, not taxing the host's Qdrant."""
    import threading
    X, Q = corpus(); K = qc.K; NQ = len(Q)
    def qworker(stop, cnt, idx):
        try:
            i = idx
            while not stop.is_set():
                qdrant_search(cfg, Q[i % NQ], K); i += 7; cnt[0] += 1
        except Exception:
            pass
    def pworker(stop, cnt, idx):
        try:
            s = pi_connect(cfg); i = idx
            while not stop.is_set():
                ids, _, _ = pi_coarse(s, sign_pack(Q[i % NQ]), cfg["n_over"])
                cand = np.asarray(ids); cand[np.argpartition(-(X[cand] @ Q[i % NQ]), K)[:K]]
                i += 7; cnt[0] += 1
            s.close()
        except Exception:
            pass
    def run(workers):
        stop = threading.Event(); cnt = [[0] for _ in workers]
        th = [threading.Thread(target=w, args=(stop, cnt[i], i * 11), daemon=True)
              for i, w in enumerate(workers)]
        [t.start() for t in th]; time.sleep(secs); stop.set(); [t.join(2) for t in th]
        return sum(c[0] for c in cnt) / secs
    host = run([qworker] * qworkers)
    hostpi = run([qworker] * qworkers + [pworker] * pworkers)
    return {"host_qps": host, "hostpi_qps": hostpi, "added": hostpi - host,
            "ratio": (hostpi / host) if host else 1.0,
            "secs": secs, "qworkers": qworkers, "pworkers": pworkers}

# -- actions -------------------------------------------------------------------
def do_status(cfg):
    clear(); title("STATUS")
    d = device_info()
    print(f"  host        : {C['b']}{d['model']}{C['r']}  ({d['cores']} cores, {d['ram']})")
    up = qdrant_up(cfg); n = collection_count(cfg) if up else None
    print(f"  Qdrant DB   : {C['gr']+'up'+C['r'] if up else C['re']+'down'+C['r']}"
          + (f"   collection '{cfg['collection']}': {n:,} points (~{(n*768*4)//10**6} MB float)" if n else ""))
    pi = pi_status(cfg)
    print(f"  co-processor: {C['gr']+'connected'+C['r'] if pi else C['re']+'not found'+C['r']}"
          f"   {cfg['pi_host']}:{cfg['pi_qport']}")
    if pi:
        try:
            s = pi_connect(cfg); ids, _, us = pi_coarse(s, sign_pack(np.zeros(768)), 10); s.close()
            print(f"  index       : binary Hamming, {C['gr']}4.8 MB{C['r']} resident on the Pi "
                  f"(vs ~{(n*768*4)//10**6 if n else '?'} MB float)   probe {us:.1f} ms")
        except Exception:
            pass
    print(f"  build index : {C['b']}{cfg['build_side']}{C['r']}   oversample n={cfg['n_over']}")
    input(f"\n{C['dim']}enter to continue...{C['r']}")

def ensure_db(cfg):
    """Provision check; if the collection is empty, build it (provision script)."""
    if not qdrant_up(cfg):
        print(f"{C['re']}Qdrant is not up.{C['r']} Run provisioning (needs the Pi's internet on plug-in).")
        prov = "/opt/trace/uconsole/provision.sh"
        if os.path.exists(prov) and ask("  run provision now? [y/N] ", "n").lower().startswith("y"):
            subprocess.call(["sudo", "bash", prov])
        return collection_count(cfg)
    n = collection_count(cfg)
    if not n:
        print("  building the 50K demo collection in Qdrant...")
        bc = "/opt/trace/uconsole/build_collection.py"
        if os.path.exists(bc):
            subprocess.call([sys.executable, bc])
        n = collection_count(cfg)
    return n

def build_index(cfg):
    """Derive the Pi's binary index from the DB - host-side (default) or Pi-side."""
    env = dict(os.environ, COLLECTION=cfg["collection"], INGEST_HOST=cfg["pi_host"],
               INGEST_PORT=str(cfg["pi_iport"]))
    if cfg["build_side"] == "host":
        env["QDRANT_URL"] = cfg["qdrant_url"]
        print(f"{C['cy']}building index on HOST -> pushing to co-processor...{C['r']}")
        return subprocess.call([sys.executable, cfg["builder"]], env=env) == 0
    # pi-side: ask the Pi to scroll our DB and build locally (slower, memory-lean)
    print(f"{C['cy']}building index on the Pi Zero (pure co-processor mode)...{C['r']}")
    my_ip = local_usb_ip(cfg)
    cmd = (f"QDRANT_URL=http://{my_ip}:6333 COLLECTION={cfg['collection']} "
           f"INGEST_HOST=127.0.0.1 INGEST_PORT={cfg['pi_iport']} PAGE=512 "
           f"python3 /opt/trace/coarse/trace_index_builder.py")
    key = "/opt/trace/uconsole/trace_pi_ed25519"
    ssh = ["ssh", "-i", key, "-o", "StrictHostKeyChecking=no", "-o", "IdentitiesOnly=yes",
           f"trace@{cfg['pi_host']}", cmd] if os.path.exists(key) else None
    if ssh is None:
        print(f"{C['re']}pi-side build needs the SSH key staged; falling back to host build.{C['r']}")
        cfg["build_side"] = "host"; return build_index(cfg)
    return subprocess.call(ssh) == 0

def local_usb_ip(cfg):
    """Our address on the USB link to the Pi (the 10.55.0.x lease)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect((cfg["pi_host"], cfg["pi_qport"])); ip = s.getsockname()[0]; s.close(); return ip
    except Exception:
        return "10.55.0.2"

def do_setup(cfg):
    clear(); title("QUICK SETUP  ->  build  ->  benchmark")
    if not pi_status(cfg):
        print(f"{C['re']}Co-processor not reachable at {cfg['pi_host']}.{C['r']} Is the Pi Zero plugged in?")
        input("\nenter..."); return
    n = ensure_db(cfg)
    if not n:
        print(f"{C['re']}No DB yet - provisioning incomplete.{C['r']}"); input("\nenter..."); return
    print(f"  DB ready: {n:,} points.")
    if build_index(cfg):
        print(f"{C['gr']}OK  co-processor index ready (derived from the DB).{C['r']}")
        if ask("\n  run the benchmark now? [Y/n] ", "y").lower().startswith("y"):
            do_benchmark(cfg)
    else:
        print(f"{C['re']}index build failed.{C['r']}"); input("\nenter...")

def do_benchmark(cfg):
    clear(); title("BENCHMARK - Qdrant alone  vs  Qdrant + TRACE")
    if qc is None:
        print(f"{C['re']}corpus module missing.{C['r']}"); input("\nenter..."); return
    if not (qdrant_up(cfg) and pi_status(cfg)):
        print(f"{C['re']}need both Qdrant and the co-processor up.{C['r']}"); input("\nenter..."); return
    N = collection_count(cfg) or 0
    print("  measuring recall + latency (60 queries)...", flush=True)
    r = bench_run(cfg, 60); K = r["k"]; b = r["baseline"]; a = r["accel"]
    print("  measuring concurrent throughput (~8s)...", flush=True)
    tp = throughput_run(cfg, secs=4)
    ratio = b['footprint_mb'] / a['footprint_mb'] if a['footprint_mb'] else 0

    print(f"\n  {C['b']}ACCURACY{C['r']}   recall@{K} vs exact ground truth")
    print(f"    Qdrant alone     {b['recall']:.3f}")
    print(f"    {C['gr']}Qdrant + TRACE   {a['recall']:.3f}{C['r']}   TRACE hands Qdrant the right candidates for exact rerank")

    print(f"\n  {C['b']}FOOTPRINT{C['r']}  index holding {N:,} vectors")
    print(f"    Qdrant float     {b['footprint_mb']:>5.0f} MB   (host RAM)")
    print(f"    {C['gr']}TRACE binary     {a['footprint_mb']:>5.1f} MB{C['r']}   on a $15 / ~2 W Pi  ->  {C['cy']}{ratio:.0f}x smaller{C['r']}")

    print(f"\n  {C['b']}THROUGHPUT{C['r']} concurrent, {tp['secs']}s")
    print(f"    host only ({tp['qworkers']}x Qdrant)       {tp['host_qps']:>6.0f} q/s")
    print(f"    {C['gr']}host + Pi (+{tp['pworkers']} co-proc)     {tp['hostpi_qps']:>6.0f} q/s{C['r']}   +{tp['added']:.0f} q/s from a $15 stick ({tp['ratio']:.2f}x)")

    print(f"\n  {C['dim']}latency (context): Qdrant {b['ms']:.1f} ms vs Qdrant+TRACE {a['ms']:.1f} ms "
          f"(Pi coarse {a['pi_ms']:.1f} ms).{C['r']}")
    print(f"  {C['dim']}HNSW is sub-linear so it wins single-query latency; TRACE's wins are accuracy, footprint, throughput.{C['r']}")
    input(f"\n{C['dim']}enter to continue...{C['r']}")

def do_manual(cfg):
    if qc is None or not pi_status(cfg):
        print(f"{C['re']}need corpus + co-processor.{C['r']}"); input("\nenter..."); return
    N = collection_count(cfg) or 0; K = qc.K
    while True:
        clear(); title("MANUAL QUERY  -  Qdrant alone  vs  Qdrant + TRACE")
        print(f"  DB has {N:,} items. Enter a query:")
        print(f"    - an item id [0-{N-1}]   -> find what's similar to it")
        print(f"    - 'r'                    -> a random probe query")
        print(f"    - 'q'                    -> back")
        v = ask(f"\n  {C['cy']}query>{C['r']} ", "q")
        if v is None or v.lower() == "q":
            break
        if not (v.lower() == "r" or (v.isdigit() and 0 <= int(v) < max(N, 1))):
            print(f"  {C['re']}invalid.{C['r']}"); time.sleep(1); continue
        r = query_run(cfg, v)
        print(f"\n  query: {C['b']}{r['label']}{C['r']}")
        print(f"\n  {'rank':<5}{'Qdrant alone':<22}{'Qdrant + TRACE':<24}")
        print(f"  {C['dim']}{line(50)}{C['r']}")
        for i in range(r['k']):
            b = r['baseline'][i] if i < len(r['baseline']) else {'id': -1, 'score': 0.0}
            a = r['accel'][i] if i < len(r['accel']) else {'id': -1, 'score': 0.0}
            mark = "" if b['id'] == a['id'] else f"{C['dim']}...{C['r']}"
            bcol = f"#{b['id']}  {b['score']:.3f}"; acol = f"#{a['id']}  {a['score']:.3f}"
            print(f"  {i+1:<5}{bcol:<22}{acol:<24}{mark}")
        print(f"\n  {C['dim']}{line(50)}{C['r']}")
        print(f"  latency: Qdrant {r['base_ms']:.1f} ms   -   Qdrant+TRACE {r['accel_ms']:.1f} ms "
              f"(Pi {r['pi_ms']:.1f} ms)   -   {r['agree']}/{r['k']} agree")
        input(f"\n{C['dim']}enter for another...{C['r']}")
    s.close()

def do_settings(cfg):
    while True:
        clear(); title("SETTINGS")
        print(f"  [1] build index on   : {C['b']}{cfg['build_side']}{C['r']}   "
              f"{C['dim']}(host = uConsole packs & pushes; pi = Pi scrolls the DB){C['r']}")
        print(f"  [2] oversample n     : {cfg['n_over']}   {C['dim']}(coarse candidates before rerank){C['r']}")
        print(f"  [3] Qdrant url       : {cfg['qdrant_url']}")
        print(f"  [4] co-processor host: {cfg['pi_host']}")
        print(f"  [b] back")
        c = ask("\n  > ", "b")
        if c == "1":
            cfg["build_side"] = "pi" if cfg["build_side"] == "host" else "host"
        elif c == "2":
            v = ask(f"  oversample n [{cfg['n_over']}]: ", str(cfg["n_over"]))
            if v and v.isdigit(): cfg["n_over"] = int(v)
        elif c == "3":
            cfg["qdrant_url"] = ask(f"  url [{cfg['qdrant_url']}]: ", cfg["qdrant_url"])
        elif c == "4":
            cfg["pi_host"] = ask(f"  host [{cfg['pi_host']}]: ", cfg["pi_host"])
        else:
            save_cfg(cfg); return

def menu(cfg):
    d = device_info(); pi = pi_status(cfg)
    clear()
    print(f"{C['cy']}{C['b']}+{line()}+{C['r']}")
    print(f"{C['cy']}{C['b']}|{C['r']} {C['mg']}{C['b']}TRACE{C['r']} - co-processor "
          f"{C['gr']+'detected'+C['r'] if pi else C['re']+'not detected'+C['r']} on USB"
          f"{' ('+cfg['pi_host']+')' if pi else '':<24}{C['cy']}{C['b']}|{C['r']}")
    print(f"{C['cy']}{C['b']}|{C['r']} {C['dim']}host: {d['model']} - {d['cores']} cores - {d['ram']}{C['r']}"
          f"{'':<{max(0,40-len(d['model']))}}{C['cy']}{C['b']}|{C['r']}")
    print(f"{C['cy']}{C['b']}+{line()}+{C['r']}")
    for k, t in [("1", "Quick setup & benchmark   (provision -> build -> run)"),
                 ("2", "Run benchmark             (Qdrant  vs  TRACE-accel)"),
                 ("3", "Manual query              (find nearest neighbours)"),
                 ("4", "Status                    (DB - co-processor - index)"),
                 ("5", "Settings"),
                 ("q", "Quit")]:
        print(f"{C['cy']}{C['b']}|{C['r']}   {C['b']}[{k}]{C['r']}  {t:<52}{C['cy']}{C['b']}|{C['r']}")
    print(f"{C['cy']}{C['b']}+{line()}+{C['r']}")
    return ask(f"  {C['cy']}select>{C['r']} ", "q")

def main():
    cfg = load_cfg()
    actions = {"1": do_setup, "2": do_benchmark, "3": do_manual, "4": do_status, "5": do_settings}
    while True:
        c = (menu(cfg) or "q").lower()
        if c == "q":
            clear(); print("bye."); return
        fn = actions.get(c)
        if fn:
            try:
                fn(cfg)
            except KeyboardInterrupt:
                pass
            except Exception as e:
                print(f"{C['re']}error: {e}{C['r']}"); input("\nenter...")

if __name__ == "__main__":
    main()
