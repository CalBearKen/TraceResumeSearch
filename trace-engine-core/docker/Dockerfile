# TRACE development container — full open-source FPGA toolchain + Claude Code.
#
# Tools: yosys, nextpnr-ice40/ecp5, icestorm (icepack/iceprog), trellis (ecppack),
#        openFPGALoader, iverilog, verilator, gtkwave  (all from OSS CAD Suite)
#        + python3 + cocotb + pytest  + Node 20 + Claude Code CLI.
#
# Base: Ubuntu 24.04 LTS — broad package support, x86_64, matches the OSS CAD
# Suite linux-x64 prebuilt bundle. The repo is bind-mounted at /work at runtime
# (see ../docker-compose.yml), so nothing from this repo is COPYed into the image.
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive
SHELL ["/bin/bash", "-c"]

# --- system deps + GUI (GTKWave) runtime libs -------------------------------
RUN apt-get update && apt-get install -y --no-install-recommends \
      git curl wget ca-certificates xz-utils jq sudo locales \
      build-essential gcc g++ make \
      python3 python3-pip python3-venv python3-dev \
      libgtk-3-0 libgl1 libglu1-mesa libcanberra-gtk3-module \
      libx11-6 libxext6 libxrender1 libxtst6 xauth \
 && locale-gen en_US.UTF-8 \
 && rm -rf /var/lib/apt/lists/*
ENV LANG=en_US.UTF-8 LC_ALL=en_US.UTF-8

# --- Node 20 + Claude Code CLI ----------------------------------------------
RUN curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
 && apt-get install -y --no-install-recommends nodejs \
 && npm install -g @anthropic-ai/claude-code \
 && rm -rf /var/lib/apt/lists/*

# --- OSS CAD Suite (latest linux-x64 release) -------------------------------
# Resolves the newest release asset via the GitHub API, extracts to /opt.
RUN set -euo pipefail; \
    url="$(curl -fsSL -H 'Accept: application/vnd.github+json' \
            https://api.github.com/repos/YosysHQ/oss-cad-suite-build/releases/latest \
          | jq -r '.assets[].browser_download_url' \
          | grep 'oss-cad-suite-linux-x64' | head -n1)"; \
    test -n "$url"; \
    echo "Fetching OSS CAD Suite: $url"; \
    curl -fL "$url" -o /tmp/oss.tgz; \
    mkdir -p /opt; tar -xzf /tmp/oss.tgz -C /opt; rm -f /tmp/oss.tgz

# Put OSS CAD Suite first so yosys/nextpnr/iverilog/verilator/gtkwave AND its
# bundled python resolve consistently. cocotb is installed INTO that python so
# the whole simulation flow shares one interpreter (avoids version-mismatch pain).
ENV PATH="/opt/oss-cad-suite/bin:/opt/oss-cad-suite/py3bin:${PATH}"

# --- cocotb + pytest into the OSS CAD Suite python --------------------------
RUN python3 -m pip install --no-cache-dir cocotb pytest \
 || python3 -m pip install --no-cache-dir --break-system-packages cocotb pytest

# Default cocotb simulator: Icarus (robust with cocotb; Verilator kept for lint).
ENV COCOTB_SIM=icarus

# pip installs pytest as a module, but the OSS-CAD-Suite python's console script is
# not on PATH. Add a tiny shim so bare `pytest ...` works everywhere (the testbench
# docstrings and Makefile use it). `python3 -m pytest` already works without this.
RUN printf '#!/bin/sh\nexec python3 -m pytest "$@"\n' > /usr/local/bin/pytest \
 && chmod +x /usr/local/bin/pytest

# Non-root user. Claude Code refuses --dangerously-skip-permissions under root, so
# full-auto mode requires a normal user. /work and the mounts are writable by this
# user on Docker Desktop bind mounts. Seed a minimal config (skip onboarding) and a
# `claude-auto` convenience alias for the bypass flag.
RUN useradd -ms /bin/bash dev \
 && mkdir -p /home/dev/.claude /home/dev/.config /home/dev/.npm \
 && printf '%s\n' '{"hasCompletedOnboarding":true,"theme":"dark"}' > /home/dev/.claude.json \
 && printf "%s\n" "alias claude-auto='claude --dangerously-skip-permissions'" >> /home/dev/.bashrc \
 && chown -R dev:dev /home/dev

# Managed (policy-tier) settings: disable the redundant in-container Claude sandbox
# (the container is the isolation boundary; the repo's host-path sandbox rules don't
# match /work). Silences the "bubblewrap/socat not installed" warning.
RUN mkdir -p /etc/claude-code \
 && printf '%s\n' '{"sandbox":{"enabled":false}}' > /etc/claude-code/managed-settings.json

USER dev
WORKDIR /work
CMD ["bash"]
