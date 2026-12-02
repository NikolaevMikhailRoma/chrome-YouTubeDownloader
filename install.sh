#!/bin/sh
# One-time setup: ffmpeg and node, the Python environment with yt-dlp, the native host for Chrome.
set -e
cd "$(dirname "$0")"
for tool in ffmpeg node; do
  command -v "$tool" >/dev/null || brew install "$tool"
done
[ -d .venv ] || python3 -m venv .venv
.venv/bin/python3 -m pip install -q --disable-pip-version-check -U -r requirements.txt
.venv/bin/python3 install_host.py
