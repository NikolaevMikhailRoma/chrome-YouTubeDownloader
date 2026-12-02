"""Shared by the extension's host and the terminal: which URLs, which formats, the yt-dlp update and the download.

    download("https://youtu.be/jNQXAC9IVRw", "~/Downloads", "max", "max", load_config(), print)
"""

import json
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

REPO = Path(__file__).resolve().parent
CONFIG = REPO / "config.json"
APP_DIR = Path.home() / "Library/Application Support/YouTubeDownloader"
UPDATE_STAMP = APP_DIR / "yt-dlp-updated"
QUALITIES = ("max", "min")
YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
VIDEO_PATH = re.compile(r"^/(shorts|live)/[\w-]+/?$")


def load_config():
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def classify(url):
    """'video', 'playlist' or None: classify("https://youtu.be/jNQXAC9IVRw") == "video"."""
    u = urlparse(url)
    if u.scheme not in ("http", "https"):
        return None
    query = parse_qs(u.query)
    if u.hostname == "youtu.be":
        return "video" if u.path.strip("/") else None
    if u.hostname in YOUTUBE_HOSTS:
        if (u.path == "/watch" and query.get("v")) or VIDEO_PATH.match(u.path):
            return "video"
        if u.path == "/playlist" and query.get("list"):
            return "playlist"
    return None


def format_spec(video, audio):
    """yt-dlp format for the qualities: format_spec("min", "max") == "wv*+ba/w"."""
    for name, value in (("video", video), ("audio", audio)):
        if value not in QUALITIES:
            raise ValueError(f"{name} quality must be max or min, not {value!r}")
    best = {"max": "b", "min": "w"}
    return f"{best[video]}v*+{best[audio]}a/{best[video]}"


def update_due(hours):
    return not UPDATE_STAMP.exists() or time.time() - UPDATE_STAMP.stat().st_mtime > hours * 3600


def update_ytdlp():
    cmd = [sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-U",
           "-r", str(REPO / "requirements.txt")]
    code = subprocess.run(cmd).returncode
    if code != 0:
        raise RuntimeError(f"yt-dlp update failed, pip exit code {code}")
    APP_DIR.mkdir(parents=True, exist_ok=True)
    UPDATE_STAMP.touch()


def download(url, folder, video, audio, config, on_event):
    """Save one video or a whole playlist into `folder`; on_event gets stage and progress dicts."""
    kind = classify(url) if isinstance(url, str) else None
    if kind is None:
        raise ValueError("Not a YouTube video or playlist page")
    folder = Path(folder).expanduser()
    if not folder.is_dir():
        raise ValueError(f"Folder not found: {folder}")
    fmt = format_spec(video, audio)
    for tool in ("ffmpeg", "node"):
        if not Path(config[tool]).is_file():
            raise ValueError(f"{tool} not found at {config[tool]}, see config.json")

    if update_due(config["yt_dlp_update_every_hours"]):
        on_event({"type": "stage", "name": "updating"})
        update_ytdlp()
    import yt_dlp  # after the update, so a fresh version is loaded

    last = {"percent": None}

    def on_progress(d):
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if d["status"] == "downloading" and total:
            percent = int(d["downloaded_bytes"] * 100 / total)
            if percent != last["percent"]:
                last["percent"] = percent
                on_event({"type": "progress", "percent": percent})

    def on_postprocess(d):
        if d["status"] == "started":
            on_event({"type": "stage", "name": "converting"})

    template = "%(playlist_title)s/%(playlist_index)s_%(title)s.%(ext)s" if kind == "playlist" else "%(title)s.%(ext)s"
    opts = {
        "format": fmt,
        "merge_output_format": "mp4",
        "postprocessors": [{"key": "FFmpegVideoConvertor", "preferedformat": "mp4"}],
        "outtmpl": str(folder / template),
        "noplaylist": kind == "video",
        "ffmpeg_location": config["ffmpeg"],
        "js_runtimes": {"node": {"path": config["node"]}},
        "cookiesfrombrowser": (config["cookies_from_browser"],),
        "quiet": True,
        "noprogress": True,
        "progress_hooks": [on_progress],
        "postprocessor_hooks": [on_postprocess],
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
    return {"title": info.get("title"), "folder": str(folder)}
