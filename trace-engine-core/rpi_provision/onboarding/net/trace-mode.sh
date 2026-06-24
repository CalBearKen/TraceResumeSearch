#!/bin/sh
# trace-mode — switch the Pi co-processor between:
#   normal    : WiFi + USB (uplink/internet-share + remote mgmt available)
#   usb-only  : SENSITIVE / air-gapped — WiFi radio BLOCKED; the device talks
#               ONLY over the USB link (10.55.0.1). No wireless attack surface,
#               no internet egress. Operate locally via the host console.
#
# Persisted via the flag file /etc/trace/usb-only and re-applied at boot by
# trace-mode.service. Toggle from the host CLI (over USB) or directly:
#   trace-mode.sh usb-only | normal | apply | status
FLAG=/etc/trace/usb-only
mkdir -p /etc/trace

apply_usb_only() {
    rfkill block wifi 2>/dev/null || true
    nmcli radio wifi off 2>/dev/null || true
    ip link set wlan0 down 2>/dev/null || true
    systemctl stop trace-natshare 2>/dev/null || true   # nothing to share without an uplink
    echo "usb-only: WiFi radio BLOCKED — comms over USB only (10.55.0.1). Internet-share off."
}

apply_normal() {
    rfkill unblock wifi 2>/dev/null || true
    nmcli radio wifi on 2>/dev/null || true
    ip link set wlan0 up 2>/dev/null || true
    systemctl start trace-natshare 2>/dev/null || true
    echo "normal: WiFi enabled (WiFi + USB)."
}

case "$1" in
    usb-only) touch "$FLAG"; apply_usb_only ;;
    normal)   rm -f "$FLAG"; apply_normal ;;
    apply)    [ -f "$FLAG" ] && apply_usb_only || apply_normal ;;   # boot-time re-apply
    status)   [ -f "$FLAG" ] && echo "mode: usb-only (WiFi disabled)" || echo "mode: normal (WiFi enabled)"
              rfkill list wifi 2>/dev/null | grep -iE "Soft|Hard" | sed 's/^/  /' ;;
    *) echo "usage: trace-mode.sh {usb-only|normal|apply|status}"; exit 1 ;;
esac
