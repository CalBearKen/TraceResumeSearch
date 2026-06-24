#!/usr/bin/env python3
"""TRACE "rubber ducky" HID launcher — types on the host keyboard (via /dev/hidg0) to open
the setup page in the host browser. OS-aware. Gated: only fires when enabled AND not yet
onboarded (or with --force). Benign: it only ever opens the local setup URL.

trace.env keys:  DUCKY_ENABLE=0|1   DUCKY_OS=windows|macos|linux   (defaults: 0 / windows)
"""
import os, sys, time

HIDG = "/dev/hidg0"
URL = "http://10.55.0.1"
ENV_FILE = "/opt/trace/trace.env"
ONBOARDED = "/var/lib/trace/onboarded"

MOD_SHIFT, MOD_GUI = 0x02, 0x08
# US-keyboard char -> (modifier, usage code)
K = {}
for i, c in enumerate("abcdefghijklmnopqrstuvwxyz"): K[c] = (0, 0x04 + i)
for i, c in enumerate("ABCDEFGHIJKLMNOPQRSTUVWXYZ"): K[c] = (MOD_SHIFT, 0x04 + i)
for i, c in enumerate("1234567890"): K[c] = (0, 0x1e + i)
for c, code in {"-":0x2d,"=":0x2e,"[":0x2f,"]":0x30,"\\":0x31,";":0x33,"'":0x34,
                "`":0x35,",":0x36,".":0x37,"/":0x38," ":0x2c}.items(): K[c] = (0, code)
for c, code in {"!":0x1e,"@":0x1f,"#":0x20,"$":0x21,"%":0x22,"^":0x23,"&":0x24,"*":0x25,
                "(":0x26,")":0x27,"_":0x2d,"+":0x2e,"{":0x2f,"}":0x30,"|":0x31,":":0x33,
                '"':0x34,"~":0x35,"<":0x36,">":0x37,"?":0x38}.items(): K[c] = (MOD_SHIFT, code)
ENTER, ESC = 0x28, 0x29


def _rep(mod=0, key=0):
    with open(HIDG, "wb") as f:
        f.write(bytes([mod, 0, key, 0, 0, 0, 0, 0]))
        f.write(bytes(8))            # release


def tap(mod, key, d=0.02):
    _rep(mod, key); time.sleep(d)


def type_str(s, d=0.012):
    for ch in s:
        if ch in K:
            m, k = K[ch]; tap(m, k, d)


def env(key, default):
    try:
        for line in open(ENV_FILE):
            if line.strip().startswith(key + "="):
                return line.strip().split("=", 1)[1]
    except FileNotFoundError:
        pass
    return default


def launch(osname):
    time.sleep(0.4)
    if osname == "windows":
        tap(MOD_GUI, 0x15); time.sleep(0.7)        # Win+R (Run)
        type_str(URL); tap(0, ENTER)
    elif osname == "macos":
        tap(MOD_GUI, 0x2c); time.sleep(0.6)        # Cmd+Space (Spotlight)
        type_str(URL); tap(0, ENTER)
    else:                                           # linux: best-effort run dialog
        tap(MOD_GUI, 0x15); time.sleep(0.6)
        type_str("xdg-open " + URL); tap(0, ENTER)


if __name__ == "__main__":
    force = "--force" in sys.argv
    if not os.path.exists(HIDG):
        sys.exit("no /dev/hidg0 (gadget HID not up)")
    if not force:
        if env("DUCKY_ENABLE", "0") != "1":
            sys.exit("ducky disabled (DUCKY_ENABLE!=1)")
        if os.path.exists(ONBOARDED):
            sys.exit("already onboarded; not firing")
    launch(env("DUCKY_OS", "windows"))
    os.makedirs(os.path.dirname(ONBOARDED), exist_ok=True)
    open(ONBOARDED, "w").write(str(time.time()))
    print("ducky fired -> opened", URL)
