"""Register the extension's native messaging host (host.py) with Google Chrome on macOS.

    .venv/bin/python3 install_host.py [--uninstall]

The launcher lives outside Dropbox: a process Chrome starts may read Dropbox only through a program macOS allowed
(Python is, /bin/sh is not), so it execs Python on host.py at once.
"""

import argparse
import base64
import hashlib
import json
from pathlib import Path

from downloader import APP_DIR, REPO

HOST_NAME = "com.nikolaev.youtube_downloader"
EXT_DIR = REPO / "extension"
PYTHON = REPO / ".venv/bin/python3"
HOST_SCRIPT = REPO / "host.py"
TARGET = Path.home() / "Library/Application Support/Google/Chrome/NativeMessagingHosts" / f"{HOST_NAME}.json"
LAUNCHER = APP_DIR / "run_host.sh"


def extension_id(public_key_b64):
    """Chrome's extension ID: first 128 bits of sha256(public key), hex digits mapped to a-p."""
    digest = hashlib.sha256(base64.b64decode(public_key_b64)).hexdigest()[:32]
    return "".join(chr(ord("a") + int(c, 16)) for c in digest)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--uninstall", action="store_true")
    args = parser.parse_args()

    if args.uninstall:
        for path in (TARGET, LAUNCHER):
            path.unlink(missing_ok=True)
            print(f"removed {path}")
        return

    APP_DIR.mkdir(parents=True, exist_ok=True)
    # Chrome gives native hosts a minimal PATH, so the paths are absolute
    LAUNCHER.write_text(f'#!/bin/sh\nexec "{PYTHON}" "{HOST_SCRIPT}" "$@"\n', encoding="utf-8")
    LAUNCHER.chmod(0o755)

    key = json.loads((EXT_DIR / "manifest.json").read_text(encoding="utf-8"))["key"]
    host = {
        "name": HOST_NAME,
        "description": "YouTube Downloader: saves videos with yt-dlp",
        "path": str(LAUNCHER),
        "type": "stdio",
        "allowed_origins": [f"chrome-extension://{extension_id(key)}/"],
    }
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(json.dumps(host, indent=2) + "\n", encoding="utf-8")
    print(f"registered {HOST_NAME}\n  {TARGET}\n  -> {LAUNCHER}\n  -> {PYTHON} {HOST_SCRIPT}")
    print(f"Next: chrome://extensions -> Developer mode -> Load unpacked -> {EXT_DIR}")


if __name__ == "__main__":
    main()
