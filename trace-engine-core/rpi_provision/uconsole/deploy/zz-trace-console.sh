# /etc/profile.d/zz-trace-console.sh
# The "popup": on the uConsole's screen (tty1), show the TRACE console. Before
# the co-processor has provisioned the box (no numpy/Qdrant yet) show a waiting
# screen and auto-launch once dependencies are installed. Quitting (q) drops to a
# normal shell; logging back in relaunches it.
if [ "$(tty)" = "/dev/tty1" ] && [ -z "$TRACE_CONSOLE" ] && [ -f /opt/trace/uconsole/trace_console.py ]; then
    export TRACE_CONSOLE=1
    clear
    if ! python3 -c "import numpy" 2>/dev/null; then
        echo
        echo "    TRACE Edge Appliance"
        echo "    ===================="
        echo
        echo "    Plug in the Pi Zero co-processor (USB) to begin."
        echo "    It shares internet, installs Qdrant, and provisions the demo."
        echo
        printf "    waiting for provisioning"
        while ! python3 -c "import numpy" 2>/dev/null; do printf "."; sleep 5; done
        echo " ready."
        sleep 1
    fi
    python3 /opt/trace/uconsole/trace_console.py
fi
