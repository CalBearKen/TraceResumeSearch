#!/bin/bash
# Install the TRACE plug-and-play USB onboarding stack onto the Pi.
# Run on the Pi from the onboarding/ directory:  sudo bash install.sh
set -e
HERE=$(cd "$(dirname "$0")" && pwd)

echo "[1/6] apt deps"
apt-get install -y -qq dnsmasq dosfstools mtools avahi-daemon 2>&1 | tail -1 || true

echo "[2/6] dirs + files"
mkdir -p /opt/trace/gadget /opt/trace/setup /opt/trace/hid /var/lib/trace
install -m755 "$HERE/gadget/trace-gadget.sh"   /opt/trace/gadget/trace-gadget.sh
install -m644 "$HERE/setup/app.py"             /opt/trace/setup/app.py
install -m755 "$HERE/hid/hid_launch.py"        /opt/trace/hid/hid_launch.py
install -m644 "$HERE/storage/START-HERE.html"  /opt/trace/START-HERE.html
[ -f /opt/trace/trace.env ] || printf 'SIG_BITS=512\nDUCKY_ENABLE=0\nDUCKY_OS=windows\n' > /opt/trace/trace.env

echo "[3/6] dnsmasq (usb0-scoped, zero-config DHCP)"
printf 'interface=usb0\nbind-interfaces\nexcept-interface=wlan0\nexcept-interface=lo\ndhcp-range=10.55.0.2,10.55.0.10,255.255.255.0,1h\ndhcp-option=usb0,3\ndhcp-option=usb0,6\nport=0\n' > /etc/dnsmasq.d/trace-usb0.conf

echo "[4/6] mass-storage setup drive"
bash "$HERE/storage/make_setup_img.sh" /opt/trace/setup_disk.img || echo "  (mtools missing? img skipped)"

echo "[5/6] systemd units"
install -m644 "$HERE/gadget/trace-gadget.service" /etc/systemd/system/trace-gadget.service
install -m644 "$HERE/setup/trace-setup.service"   /etc/systemd/system/trace-setup.service
systemctl daemon-reload
systemctl enable dnsmasq trace-gadget trace-setup >/dev/null 2>&1

echo "[6/6] mDNS name (trace.local)"
sed -i 's/^#\?host-name=.*/host-name=trace/' /etc/avahi/avahi-daemon.conf 2>/dev/null || true
systemctl restart avahi-daemon 2>/dev/null || true

echo "DONE. Apply now:  sudo systemctl restart trace-gadget trace-setup"
echo "Persists across reboot. Setup UI: http://10.55.0.1  /  http://trace.local"
