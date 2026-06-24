#!/bin/bash
# TRACE Pi Zero 2 W — first-boot provisioning (USB-gadget Ethernet + SSH + WiFi fallback)
# Runs ONCE via systemd.run in cmdline.txt, then removes its own hook and reboots.
set +e
BOOT=/boot/firmware
LOG="$BOOT/firstrun.log"
exec >>"$LOG" 2>&1
echo "===== TRACE firstrun $(date) ====="

# --- hostname ---
echo "trace-pi" >/etc/hostname
if grep -q "127.0.1.1" /etc/hosts; then
  sed -i "s/127.0.1.1.*/127.0.1.1\ttrace-pi/" /etc/hosts
else
  printf '127.0.1.1\ttrace-pi\n' >>/etc/hosts
fi

# --- user 'trace' (+passwordless sudo, console recovery password) ---
if ! id trace >/dev/null 2>&1; then
  useradd -m -s /bin/bash trace
fi
echo 'trace:trace-pi-2026' | chpasswd
for g in sudo adm dialout cdrom audio video plugdev games users input netdev gpio i2c spi render; do
  usermod -aG "$g" trace 2>/dev/null
done
echo 'trace ALL=(ALL) NOPASSWD:ALL' >/etc/sudoers.d/010-trace-nopasswd
chmod 440 /etc/sudoers.d/010-trace-nopasswd

# --- SSH server + authorized key (key-based login for the autonomous loop) ---
install -d -m 700 -o trace -g trace /home/trace/.ssh
cat >/home/trace/.ssh/authorized_keys <<'KEYEOF'
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIEhlMySQq4fE7GbdauqdXU09JB7n1QcYPYVJUxgBa9yf trace-pi-autoloop
KEYEOF
chown trace:trace /home/trace/.ssh/authorized_keys
chmod 600 /home/trace/.ssh/authorized_keys
systemctl enable ssh
systemctl start ssh

# --- usb0 static IP (deterministic USB-gadget link; host side = 10.55.0.2) ---
cat >/etc/NetworkManager/system-connections/usb0.nmconnection <<'NMEOF'
[connection]
id=usb0
type=ethernet
interface-name=usb0
autoconnect=true
autoconnect-priority=100
[ethernet]
[ipv4]
method=manual
address1=10.55.0.1/24
[ipv6]
method=ignore
NMEOF
chmod 600 /etc/NetworkManager/system-connections/usb0.nmconnection
chown root:root /etc/NetworkManager/system-connections/usb0.nmconnection

# --- WiFi fallback: reads $BOOT/wifi.txt (lines: SSID=, PSK=, optional COUNTRY=) ---
if [ -f "$BOOT/wifi.txt" ]; then
  SSID=$(grep -i '^SSID=' "$BOOT/wifi.txt" | head -1 | cut -d= -f2- | tr -d '\r\n')
  PSK=$(grep -i '^PSK='   "$BOOT/wifi.txt" | head -1 | cut -d= -f2- | tr -d '\r\n')
  CC=$(grep -i '^COUNTRY=' "$BOOT/wifi.txt" | head -1 | cut -d= -f2- | tr -d '\r\n')
  [ -z "$CC" ] && CC=US
  if [ -n "$SSID" ]; then
    raspi-config nonint do_wifi_country "$CC" 2>/dev/null
    rfkill unblock wifi 2>/dev/null
    cat >/etc/NetworkManager/system-connections/wifi-fallback.nmconnection <<WIFIEOF
[connection]
id=wifi-fallback
type=wifi
interface-name=wlan0
autoconnect=true
[wifi]
mode=infrastructure
ssid=$SSID
[wifi-security]
key-mgmt=wpa-psk
psk=$PSK
[ipv4]
method=auto
[ipv6]
method=ignore
WIFIEOF
    chmod 600 /etc/NetworkManager/system-connections/wifi-fallback.nmconnection
    chown root:root /etc/NetworkManager/system-connections/wifi-fallback.nmconnection
  fi
fi

# --- mDNS so 'trace-pi.local' resolves ---
systemctl enable avahi-daemon 2>/dev/null

# --- remove the one-shot first-boot hook from cmdline (keep modules-load) ---
sed -i 's| systemd.run=[^ ]*||g; s| systemd.run_success_action=[^ ]*||g; s| systemd.unit=[^ ]*||g' "$BOOT/cmdline.txt"

echo "===== TRACE firstrun complete $(date) ====="
exit 0
