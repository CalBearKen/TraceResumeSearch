#!/bin/sh
# trace-natshare — share the Pi Zero's uplink (WiFi) internet with USB-gadget
# clients (the uConsole co-processor host). Masquerades the usb0 subnet out the
# uplink so a plugged-in host gets internet through the Pi Zero.
#
# Idempotent: safe to re-run. Reverses with `trace-natshare.sh down`.
# Pairs with the gateway-advertising dnsmasq config (trace-usb0.conf) which hands
# the client 10.55.0.1 as its default route + public DNS.
set -e

LAN="${LAN:-usb0}"
SUBNET="${SUBNET:-10.55.0.0/24}"
# Uplink = whatever currently owns the default route (wlan0 here; eth0 if wired).
UPLINK="${UPLINK:-$(ip route show default 2>/dev/null | awk '{print $5; exit}')}"
UPLINK="${UPLINK:-wlan0}"
# Web portal forward: expose the uConsole's portal on the LAN via this Pi.
UCONSOLE_IP="${UCONSOLE_IP:-10.55.0.2}"
PORTAL_PORT="${PORTAL_PORT:-8080}"

if [ "$1" = "down" ]; then
    iptables -t nat -D POSTROUTING -s "$SUBNET" -o "$UPLINK" -j MASQUERADE 2>/dev/null || true
    iptables -D FORWARD -i "$LAN" -o "$UPLINK" -j ACCEPT 2>/dev/null || true
    iptables -D FORWARD -i "$UPLINK" -o "$LAN" -m state --state RELATED,ESTABLISHED -j ACCEPT 2>/dev/null || true
    iptables -t nat -D PREROUTING -i "$UPLINK" -p tcp --dport "$PORTAL_PORT" -j DNAT --to-destination "$UCONSOLE_IP:$PORTAL_PORT" 2>/dev/null || true
    iptables -t nat -D POSTROUTING -p tcp -d "$UCONSOLE_IP" --dport "$PORTAL_PORT" -j MASQUERADE 2>/dev/null || true
    iptables -D FORWARD -p tcp -d "$UCONSOLE_IP" --dport "$PORTAL_PORT" -j ACCEPT 2>/dev/null || true
    echo "trace-natshare: tore down NAT for $SUBNET via $UPLINK"
    exit 0
fi

# 1. enable IPv4 forwarding
sysctl -w net.ipv4.ip_forward=1 >/dev/null

# 2. NAT masquerade the LAN subnet out the uplink (check-then-add = idempotent)
iptables -t nat -C POSTROUTING -s "$SUBNET" -o "$UPLINK" -j MASQUERADE 2>/dev/null \
  || iptables -t nat -A POSTROUTING -s "$SUBNET" -o "$UPLINK" -j MASQUERADE

# 3. allow forwarding LAN -> uplink (new) and uplink -> LAN (replies)
iptables -C FORWARD -i "$LAN" -o "$UPLINK" -j ACCEPT 2>/dev/null \
  || iptables -A FORWARD -i "$LAN" -o "$UPLINK" -j ACCEPT
iptables -C FORWARD -i "$UPLINK" -o "$LAN" -m state --state RELATED,ESTABLISHED -j ACCEPT 2>/dev/null \
  || iptables -A FORWARD -i "$UPLINK" -o "$LAN" -m state --state RELATED,ESTABLISHED -j ACCEPT

# 4. expose the uConsole's web portal on the LAN through this Pi (DNAT + SNAT)
iptables -t nat -C PREROUTING -i "$UPLINK" -p tcp --dport "$PORTAL_PORT" -j DNAT --to-destination "$UCONSOLE_IP:$PORTAL_PORT" 2>/dev/null \
  || iptables -t nat -A PREROUTING -i "$UPLINK" -p tcp --dport "$PORTAL_PORT" -j DNAT --to-destination "$UCONSOLE_IP:$PORTAL_PORT"
iptables -t nat -C POSTROUTING -p tcp -d "$UCONSOLE_IP" --dport "$PORTAL_PORT" -j MASQUERADE 2>/dev/null \
  || iptables -t nat -A POSTROUTING -p tcp -d "$UCONSOLE_IP" --dport "$PORTAL_PORT" -j MASQUERADE
iptables -C FORWARD -p tcp -d "$UCONSOLE_IP" --dport "$PORTAL_PORT" -j ACCEPT 2>/dev/null \
  || iptables -A FORWARD -p tcp -d "$UCONSOLE_IP" --dport "$PORTAL_PORT" -j ACCEPT

echo "trace-natshare: sharing internet $SUBNET --($LAN)--> [Pi Zero] --($UPLINK)--> uplink"
echo "  ip_forward=$(cat /proc/sys/net/ipv4/ip_forward)  uplink=$UPLINK"
echo "  portal: $UPLINK:$PORTAL_PORT --> $UCONSOLE_IP:$PORTAL_PORT"
