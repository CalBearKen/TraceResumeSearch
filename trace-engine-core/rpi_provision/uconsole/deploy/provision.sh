#!/bin/sh
# TRACE uConsole provisioning — install Qdrant + build the main DB, ONCE the Pi
# Zero co-processor supplies internet over USB. Idempotent; safe to re-run, and
# re-triggered by udev each time the co-processor is plugged in.
set -e
LOG=/var/log/trace-provision.log
exec >>"$LOG" 2>&1
echo "=== provision $(date) ==="
mkdir -p /var/lib/trace
MARK=/var/lib/trace/provisioned

wait_online() {
    # short wait: if the Pi is plugged in, internet comes up in a few seconds.
    # If not, exit cleanly — udev re-triggers us when the co-processor appears.
    for _ in $(seq 1 20); do
        ping -c1 -W2 1.1.1.1 >/dev/null 2>&1 && return 0
        sleep 2
    done
    return 1
}

echo "[provision] waiting for internet (the Pi Zero shares its WiFi over USB)..."
if ! wait_online; then
    echo "[provision] no internet yet; will retry on next co-processor plug-in"
    exit 0
fi
echo "[provision] online."

# 1. base packages (once)
if [ ! -f "$MARK" ]; then
    export DEBIAN_FRONTEND=noninteractive
    apt-get update
    apt-get install -y docker.io python3-numpy python3-pip curl
    systemctl enable --now docker
    touch "$MARK"
fi

# 2. Qdrant container (idempotent; storage persists offline)
if ! docker ps -a --format '{{.Names}}' | grep -qx qdrant; then
    docker run -d --name qdrant --restart unless-stopped \
        -p 6333:6333 -p 6334:6334 -v /var/lib/trace/qdrant:/qdrant/storage qdrant/qdrant
else
    docker start qdrant 2>/dev/null || true
fi

# 3. wait for Qdrant to answer
echo "[provision] waiting for Qdrant..."
for _ in $(seq 1 40); do curl -fsS -m3 http://localhost:6333/ >/dev/null 2>&1 && break; sleep 2; done

# 4. build the main DB collection (idempotent)
python3 /opt/trace/uconsole/build_collection.py

echo "[provision] DONE: Qdrant + main DB ready. The console can now build the"
echo "            co-processor index and run the benchmark."
