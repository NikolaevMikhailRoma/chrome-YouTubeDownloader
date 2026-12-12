"""Native messaging host of the extension, one request per process; Chrome starts it through install_host.py's launcher.

    {"cmd": "targets", "url": ...}                        -> what the page offers and what the shortcut saves
    {"cmd": "entries", "url", "kind": ...}                -> a playlist's or a channel's videos
    {"cmd": "download", "url", "folder", "video", "audio": value or null, "playlist": {"title", "number"} or null}
                                                          -> stage, progress, then done or error
    {"cmd": "pick_folder"}                                -> folder or cancelled
    {"cmd": "config"}                                     -> the defaults from config.json
"""

import json
import logging
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

from downloader import default_kind, download, entries, load_config, targets

LOG_FILE = Path.home() / "Library/Logs/YouTubeDownloader.log"

log = logging.getLogger("youtube_downloader")


def read_message(stream):
    """One message from Chrome, or None when the stream is closed."""
    head = stream.read(4)
    if len(head) < 4:
        return None
    (size,) = struct.unpack("=I", head)
    return json.loads(stream.read(size).decode("utf-8"))


def write_message(stream, obj):
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    stream.write(struct.pack("=I", len(data)))
    stream.write(data)
    stream.flush()


def pick_folder():
    # `activate` brings osascript's dialog in front of Chrome
    result = subprocess.run(
        ["/usr/bin/osascript", "-e", "activate", "-e", 'POSIX path of (choose folder with prompt "Download folder")'],
        capture_output=True, text=True,
    )
    if result.returncode == 0:
        return {"type": "folder", "path": str(Path(result.stdout.strip()))}
    if "(-128)" in result.stderr:
        return {"type": "cancelled"}
    raise RuntimeError(result.stderr.strip())


def handle(msg, send, config):
    if not isinstance(msg, dict):
        raise ValueError(f"bad request {msg!r}")
    cmd = msg.get("cmd")
    if cmd == "targets":
        url = msg.get("url") or ""
        return {"type": "targets", "targets": targets(url), "default": default_kind(url)}
    if cmd == "entries":
        return {"type": "entries", **entries(msg.get("url"), msg.get("kind"), config)}
    if cmd == "download":
        result = download(msg.get("url"), msg.get("folder") or config["default_folder"],
                          msg.get("video") or config["video_quality"], msg.get("audio") or config["audio_quality"],
                          config, send, msg.get("playlist"))
        return {"type": "done", **result}
    if cmd == "pick_folder":
        return pick_folder()
    if cmd == "config":
        return {"type": "config", "folder": config["default_folder"],
                "video": config["video_quality"], "audio": config["audio_quality"]}
    raise ValueError(f"unknown command {cmd!r}")


def main():
    # Chrome's pipe is kept for messages only; fd 1 and 2 go to the log so yt-dlp, pip and ffmpeg can't corrupt it.
    out = os.fdopen(os.dup(1), "wb")
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    log_fd = os.open(LOG_FILE, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
    os.dup2(log_fd, 1)
    os.dup2(log_fd, 2)
    logging.basicConfig(stream=sys.stderr, level=logging.INFO, format="%(asctime)s %(message)s")

    def send(obj):
        write_message(out, obj)

    msg = read_message(sys.stdin.buffer)
    log.info("request %s", msg)
    try:
        reply = handle(msg, send, load_config())
    except Exception as e:
        log.exception("failed")
        reply = {"type": "error", "text": re.sub(r"^ERROR:\s*", "", str(e))}
    log.info("reply %s", reply)
    send(reply)


if __name__ == "__main__":
    main()
