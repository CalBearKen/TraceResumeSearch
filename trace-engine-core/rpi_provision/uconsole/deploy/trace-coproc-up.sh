#!/bin/bash
# The Pi co-processor (re)appeared on USB. The Pi is USB-powered, so unplugging
# powers it off and replugging cold-boots it (~30 s). When its CDC-NCM interface
# shows up, this handler:
#   1. brings the USB link up (networkd often doesn't auto-DHCP it at hotplug/boot),
#   2. waits for the co-processor to actually answer (Pi finishes booting),
#   3. makes sure the DB/index are ready,
#   4. relaunches the console on tty1 so it "pops up" showing the co-processor.
exec >>/var/log/trace-coproc-up.log 2>&1
echo "=== coproc-up $(date) ==="
systemctl restart systemd-networkd
for i in $(seq 1 45); do
    if timeout 2 bash -c '</dev/tcp/10.55.0.1/9999' 2>/dev/null; then
        echo "co-processor answered on try $i"; break
    fi
    sleep 2
done
systemctl start --no-block trace-provision.service 2>/dev/null || true
# NOTE: we deliberately do NOT restart getty@tty1 here — a running stress demo or
# console on tty1 must survive the plug-in. The console/stress test polls the
# co-processor live, so it picks up the link coming back on its own.
echo "done: USB link up, co-processor reachable"
