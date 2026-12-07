# Lightweight Headed Virtual Desktop for Agent Computer on macOS / non-Wayland hosts
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive
ENV DISPLAY=:99

RUN apt-get update && apt-get install -y --no-install-recommends \
    xvfb fluxbox xdotool scrot imagemagick x11-utils xterm \
    curl ca-certificates git python3 nodejs npm \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /workspace
CMD ["sh", "-c", "Xvfb :99 -screen 0 1440x900x24 & sleep 1 && fluxbox & tail -f /dev/null"]
