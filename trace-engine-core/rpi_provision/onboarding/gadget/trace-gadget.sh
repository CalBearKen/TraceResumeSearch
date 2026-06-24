#!/bin/bash
# TRACE composite USB gadget (configfs/libcomposite):
#   CDC-NCM (driverless network on Win11/macOS/Linux) + HID keyboard ("ducky") + Mass Storage.
# Usage: trace-gadget.sh up | down
set -e
GADGET=/sys/kernel/config/usb_gadget/trace
UDC=$(ls /sys/class/udc | head -n1)
IMG=${TRACE_MSD_IMG:-/opt/trace/setup_disk.img}

teardown() {
  if [ -d "$GADGET" ]; then
    echo "" > "$GADGET/UDC" 2>/dev/null || true
    for f in ncm.usb0 hid.usb0 mass_storage.usb0; do rm -f "$GADGET/configs/c.1/$f" 2>/dev/null || true; done
    rmdir "$GADGET"/configs/c.1/strings/0x409 2>/dev/null || true
    rmdir "$GADGET"/configs/c.1 2>/dev/null || true
    for f in ncm.usb0 hid.usb0 mass_storage.usb0; do rmdir "$GADGET/functions/$f" 2>/dev/null || true; done
    rmdir "$GADGET"/strings/0x409 2>/dev/null || true
    rmdir "$GADGET" 2>/dev/null || true
  fi
}

if [ "$1" = "down" ]; then teardown; echo "gadget down"; exit 0; fi

modprobe -r g_ether 2>/dev/null || true        # free legacy gadget
modprobe libcomposite
teardown                                        # idempotent

mkdir -p "$GADGET"; cd "$GADGET"
echo 0x1d6b > idVendor                          # Linux Foundation
echo 0x0104 > idProduct                         # Multifunction Composite Gadget
echo 0x0100 > bcdDevice; echo 0x0200 > bcdUSB
echo 0xEF > bDeviceClass; echo 0x02 > bDeviceSubClass; echo 0x01 > bDeviceProtocol   # IAD composite
mkdir -p strings/0x409
echo "TRACE" > strings/0x409/manufacturer
echo "TRACE Edge Appliance" > strings/0x409/product
echo "trace0001" > strings/0x409/serialnumber

mkdir -p configs/c.1/strings/0x409
echo "TRACE setup" > configs/c.1/strings/0x409/configuration
echo 250 > configs/c.1/MaxPower

# --- CDC-NCM (network) ---
mkdir -p functions/ncm.usb0
echo "4a:61:64:55:53:42" > functions/ncm.usb0/host_addr
echo "4a:61:64:55:53:43" > functions/ncm.usb0/dev_addr

# --- HID keyboard (boot protocol) ---
mkdir -p functions/hid.usb0
echo 1 > functions/hid.usb0/protocol
echo 1 > functions/hid.usb0/subclass
echo 8 > functions/hid.usb0/report_length
printf '\x05\x01\x09\x06\xa1\x01\x05\x07\x19\xe0\x29\xe7\x15\x00\x25\x01\x75\x01\x95\x08\x81\x02\x95\x01\x75\x08\x81\x03\x95\x05\x75\x01\x05\x08\x19\x01\x29\x05\x91\x02\x95\x01\x75\x03\x91\x03\x95\x06\x75\x08\x15\x00\x25\x65\x05\x07\x19\x00\x29\x65\x81\x00\xc0' > functions/hid.usb0/report_desc

# --- Mass storage (only if the setup image exists) ---
if [ -f "$IMG" ]; then
  mkdir -p functions/mass_storage.usb0
  echo 1 > functions/mass_storage.usb0/stall
  echo 1 > functions/mass_storage.usb0/lun.0/ro
  echo 1 > functions/mass_storage.usb0/lun.0/removable
  echo 0 > functions/mass_storage.usb0/lun.0/cdrom
  echo "$IMG" > functions/mass_storage.usb0/lun.0/file
fi

ln -s functions/ncm.usb0 configs/c.1/
ln -s functions/hid.usb0 configs/c.1/
[ -d functions/mass_storage.usb0 ] && ln -s functions/mass_storage.usb0 configs/c.1/

echo "$UDC" > UDC
echo "TRACE gadget UP on $UDC : ncm + hid$([ -f "$IMG" ] && echo ' + mass_storage')"
