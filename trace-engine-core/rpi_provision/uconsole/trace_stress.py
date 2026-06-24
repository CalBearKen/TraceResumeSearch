#!/usr/bin/env python3
"""TRACE stress demo — flood a busy host until Qdrant lags, then plug in the Pi
Zero co-processor to divert load and watch the lag drop, live.

To make the realistic "host CPU is busy with the app" regime visible, Qdrant is
constrained to HOST_CPUS cores while the demo runs (restored on exit). A closed
loop of WORKERS queries keeps the host saturated: p50/p95 latency sit in the red.
When the co-processor appears on USB, DIVERT of the queries are sent to the Pi
(binary coarse, offloaded @ ~2 W) — throughput jumps, latency drops to green.
Unplug it and the lag returns. Live TTY dashboard.

  WORKERS    concurrent queries (default 28)
  DIVERT     fraction to the Pi when present (default 0.5)
  HOST_CPUS  cores Qdrant may use during the demo (default 1; "" to skip)
"""
import collections, os, random, subprocess, sys, threading, time
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, "/opt/trace/uconsole")
import trace_console as tc

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

cfg = tc.load_cfg()
WORKERS = int(os.environ.get("WORKERS", "28"))
DIVERT = float(os.environ.get("DIVERT", "0.5"))
HOST_CPUS = os.environ.get("HOST_CPUS", "1")
K = 10

C = {"r": "\033[0m", "b": "\033[1m", "dim": "\033[2m", "gr": "\033[32m",
     "ye": "\033[33m", "re": "\033[31m", "cy": "\033[36m", "mg": "\033[35m"}
BLK = "▁▂▃▄▅▆▇█"

STOP = threading.Event()
PI_ON = threading.Event()
LOCK = threading.Lock()
WIN = collections.deque(maxlen=8000)   # (done_ts, latency_ms, path)
SPARK = collections.deque(maxlen=48)
Q = None


def pctl(a, p):
    if not a:
        return 0.0
    s = sorted(a); return s[min(len(s) - 1, int(len(s) * p / 100))]


def set_cpus(n):
    if not HOST_CPUS:
        return
    try:
        subprocess.run(["sudo", "docker", "update", f"--cpus={n}", "qdrant"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
    except Exception:
        pass


def worker(idx):
    rng = random.Random(idx * 7 + 1); pi = None
    while not STOP.is_set():
        qv = Q[rng.randrange(len(Q))]
        use_pi = PI_ON.is_set() and rng.random() < DIVERT
        t = time.perf_counter()
        try:
            if use_pi:
                if pi is None:
                    pi = tc.pi_connect(cfg)
                tc.pi_coarse(pi, tc.sign_pack(qv), cfg["n_over"]); path = "pi"
            else:
                tc.qdrant_search(cfg, qv, K); path = "host"
        except Exception:
            if pi is not None:
                try: pi.close()
                except Exception: pass
                pi = None
            time.sleep(0.1); continue
        with LOCK:
            WIN.append((time.perf_counter(), (time.perf_counter() - t) * 1000, path))


def watcher():
    while not STOP.is_set():
        (PI_ON.set if tc.pi_status(cfg) else PI_ON.clear)()
        time.sleep(1.2)


def bar(val, lo, hi, width=22):
    f = max(0.0, min(1.0, (val - lo) / (hi - lo))) if hi > lo else 0
    n = int(round(f * width)); return "#" * n + "-" * (width - n)


def render():
    sys.stdout.write("\033[2J\033[H")
    while not STOP.is_set():
        now = time.perf_counter()
        with LOCK:
            recent = [m for (ts, m, _) in WIN if now - ts <= 2.0]
            qps = sum(1 for (ts, _, _) in WIN if now - ts <= 1.0)
            pi_n = sum(1 for (ts, _, p) in WIN if now - ts <= 2.0 and p == "pi")
        p50, p95 = pctl(recent, 50), pctl(recent, 95)
        share = (pi_n / len(recent)) if recent else 0.0
        SPARK.append(p50); smax = max(SPARK) or 1.0
        spark = "".join(BLK[min(7, int(v / smax * 7))] for v in SPARK)
        col = C["gr"] if p50 < 120 else C["ye"] if p50 < 300 else C["re"]
        on = PI_ON.is_set()
        out = ["\033[H"]; L = lambda s="": out.append(s + "\033[K\n")
        L(f"{C['mg']}{C['b']}  TRACE STRESS TEST{C['r']}  ·  query flood   "
          f"{C['dim']}({WORKERS} workers" + (f", host={HOST_CPUS} CPU" if HOST_CPUS else "") + f"){C['r']}")
        L(f"  {C['dim']}{'='*60}{C['r']}")
        L(f"   throughput        : {C['b']}{qps:4d}{C['r']} q/s")
        L(f"   latency  p50      : {col}{C['b']}{p50:6.0f} ms{C['r']}  [{col}{bar(p50,0,800)}{C['r']}]")
        L(f"            p95      : {p95:6.0f} ms")
        L(f"   co-processor      : " + (f"{C['gr']}● connected{C['r']} ({cfg['pi_host']})" if on
                                        else f"{C['re']}— not connected{C['r']}"))
        pcol = C["gr"] if share > 0.05 else C["dim"]
        L(f"   diverted to Pi    : {pcol}{share*100:4.0f}%{C['r']}"
          + (f"  {C['dim']}offloaded @ ~2 W{C['r']}" if share > 0.05 else ""))
        L(f"  {C['dim']}{'='*60}{C['r']}")
        L(f"   p50 {col}{spark}{C['r']}")
        if on and share > 0.05 and p50 < 300:
            L(f"   {C['gr']}{C['b']}STATUS: CO-PROCESSOR DIVERTING — throughput up, lag down{C['r']}")
        elif on and share > 0.05:
            L(f"   {C['ye']}{C['b']}STATUS: co-processor diverting — recovering...{C['r']}")
        elif p50 >= 300:
            L(f"   {C['re']}{C['b']}STATUS: HOST SATURATED — plug in the co-processor{C['r']}")
        else:
            L(f"   {C['ye']}STATUS: ramping up the flood...{C['r']}")
        L(f"  {C['dim']}{'='*60}{C['r']}")
        L(f"  {C['dim']}Ctrl-C to stop (restores host CPUs). Unplug the Pi and the lag returns.{C['r']}")
        sys.stdout.write("".join(out)); sys.stdout.flush()
        time.sleep(0.4)


def main():
    global Q
    if not tc.qdrant_up(cfg):
        print("Qdrant is not up on the host — provision first."); return
    print("loading query set ...", flush=True)
    _, Q = tc.corpus()
    if HOST_CPUS:
        print(f"constraining host (Qdrant -> {HOST_CPUS} CPU) to simulate a busy host ...", flush=True)
        set_cpus(HOST_CPUS)
    print(f"flooding with {WORKERS} concurrent workers ...", flush=True); time.sleep(0.5)
    threads = [threading.Thread(target=worker, args=(i,), daemon=True) for i in range(WORKERS)]
    threads.append(threading.Thread(target=watcher, daemon=True))
    for t in threads:
        t.start()
    try:
        render()
    except KeyboardInterrupt:
        pass
    finally:
        STOP.set()
        if HOST_CPUS:
            set_cpus("4")   # restore
        time.sleep(0.3); sys.stdout.write(C["r"] + "\n\nstopped (host CPUs restored).\n")


if __name__ == "__main__":
    main()
