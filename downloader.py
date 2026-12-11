"""Shared by the extension's host and the terminal: which URLs, which formats, the yt-dlp update and the download.

    download("https://youtu.be/jNQXAC9IVRw", "video", "~/Downloads", "max", "max", load_config(), print)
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
KINDS = ("video", "playlist", "channel")
YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
VIDEO_PATH = re.compile(r"^/(shorts|live)/[\w-]+/?$")
CHANNEL_PATH = re.compile(r"^/(@[^/]+|channel/[\w-]+|c/[^/]+|user/[^/]+)(/|$)")
# video-only streams: one with its own audio brings YouTube's default track, often a dub
FORMAT = "bv+ba/b"


def load_config():
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def targets(url):
    """What a page offers, kind -> URL, in the shortcut's order of preference; a video's channel is found later.

        targets("https://youtu.be/X?list=Y") == {"video": "https://www.youtube.com/watch?v=X",
            "playlist": "https://www.youtube.com/playlist?list=Y", "channel": "https://www.youtube.com/watch?v=X"}
    """
    u = urlparse(url)
    if u.scheme not in ("http", "https"):
        return {}
    query = parse_qs(u.query)
    found = {}
    if u.hostname == "youtu.be" and u.path.strip("/"):
        found["video"] = f"https://www.youtube.com/watch?v={u.path.strip('/')}"
    elif u.hostname in YOUTUBE_HOSTS:
        if u.path == "/watch" and query.get("v"):
            found["video"] = f"https://www.youtube.com/watch?v={query['v'][0]}"
        elif VIDEO_PATH.match(u.path):
            found["video"] = f"https://www.youtube.com{u.path}"
    if query.get("list") and ("video" in found or (u.hostname in YOUTUBE_HOSTS and u.path == "/playlist")):
        found["playlist"] = f"https://www.youtube.com/playlist?list={query['list'][0]}"
    if "video" in found:
        found["channel"] = found["video"]
    elif u.hostname in YOUTUBE_HOSTS and (channel := CHANNEL_PATH.match(u.path)):
        found["channel"] = f"https://www.youtube.com/{channel[1]}/videos"
    return found


def default_kind(url):
    """What the shortcut saves: default_kind("https://www.youtube.com/watch?v=X&list=Y") == "video"."""
    return next(iter(targets(url)), None)


def format_sort(video, audio):
    """yt-dlp sort order for the qualities: format_sort("min", "max") == ["lang", "+res"]."""
    for name, value in (("video", video), ("audio", audio)):
        if value not in QUALITIES:
            raise ValueError(f"{name} quality must be max or min, not {value!r}")
    # "lang" leads so a smaller stream never wins over the original audio language: YouTube adds dubbed tracks
    return ["lang"] + ["+res"] * (video == "min") + ["+abr"] * (audio == "min")


class Log:
    """yt-dlp logger: warnings and errors go to stderr as before, errors are also kept for the summary."""

    def __init__(self):
        self.errors = []

    def debug(self, msg):
        pass

    def warning(self, msg):
        print(f"WARNING: {msg}", file=sys.stderr)

    def error(self, msg):
        print(msg, file=sys.stderr)
        self.errors.append(re.sub(r"^ERROR:\s*", "", msg))


def saved(entry):
    """True when the video's final file is on disk, downloaded now or before."""
    return bool(entry) and any(Path(d["filepath"]).is_file()
                               for d in entry.get("requested_downloads", []) if d.get("filepath"))


def already_saved(path):
    """True when the folder holds this video under any number: 012_Title.mp4 for the path 007_Title.NA."""
    title = path.stem.split("_", 1)[1]
    return any(f.stem.split("_", 1)[-1] == title for f in path.parent.glob("*.mp4"))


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


def download(url, kind, folder, video, audio, config, on_event):
    """Save the page's video, playlist or channel (kind) into `folder`; on_event gets stage and progress dicts."""
    found = targets(url) if isinstance(url, str) else {}
    if not found:
        raise ValueError("Not a YouTube video, playlist or channel page")
    if kind not in found:
        raise ValueError(f"This page has no {kind} to download")
    url = found[kind]
    folder = Path(folder).expanduser()
    if not folder.is_dir():
        raise ValueError(f"Folder not found: {folder}")
    sort = format_sort(video, audio)
    for tool in ("ffmpeg", "node"):
        if not Path(config[tool]).is_file():
            raise ValueError(f"{tool} not found at {config[tool]}, see config.json")

    if update_due(config["yt_dlp_update_every_hours"]):
        on_event({"type": "stage", "name": "updating"})
        update_ytdlp()
    import yt_dlp  # after the update, so a fresh version is loaded

    last = {"percent": None}
    existing = []

    def on_progress(d):
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if d["status"] == "downloading" and total:
            percent = int(d["downloaded_bytes"] * 100 / total)
            if percent != last["percent"]:
                last["percent"] = percent
                info = d["info_dict"]
                event = {"type": "progress", "percent": percent, "speed": d.get("speed"),
                         "title": info.get("playlist_title") or info.get("title")}
                if kind != "video":
                    event.update(item=info.get("playlist_autonumber"), items=info.get("n_entries"))
                on_event(event)

    def on_postprocess(d):
        if d["status"] == "started":
            on_event({"type": "stage", "name": "converting"})

    def skip_saved(info, *, incomplete):
        # True marks a playlist's list entry, whose title may be YouTube's translation; later calls carry the real one
        if incomplete is True or not already_saved(Path(ydl.prepare_filename(info))):
            return None
        existing.append(info.get("title"))
        return "already in the folder"

    template = "%(title)s.%(ext)s" if kind == "video" else "%(playlist_title)s/%(playlist_index)s_%(title)s.%(ext)s"
    log = Log()
    opts = {
        "format": FORMAT,
        "format_sort": sort,
        "merge_output_format": "mp4",
        "postprocessors": [{"key": "FFmpegVideoConvertor", "preferedformat": "mp4"}],
        "outtmpl": str(folder / template),
        "noplaylist": kind == "video",
        "ffmpeg_location": config["ffmpeg"],
        "js_runtimes": {"node": {"path": config["node"]}},
        "cookiesfrombrowser": (config["cookies_from_browser"],),
        "quiet": True,
        "noprogress": True,
        "logger": log,
        # a private or deleted video skips only itself, the summary counts it
        "ignoreerrors": kind != "video",
        "match_filter": None if kind == "video" else skip_saved,
        "progress_hooks": [on_progress],
        "postprocessor_hooks": [on_postprocess],
    }
    def nothing(what):
        # with ignoreerrors yt-dlp returns None instead of raising, the reason is in the log
        return RuntimeError(log.errors[-1] if log.errors else f"yt-dlp found no {what}")

    with yt_dlp.YoutubeDL(opts) as ydl:
        if kind == "channel" and "video" in found:
            page = ydl.extract_info(url, download=False, process=False)
            if not page:
                raise nothing("video for its channel")
            url = page["channel_url"] + "/videos"
        info = ydl.extract_info(url, download=True)
    if kind == "video":
        return {"title": info.get("title"), "folder": str(folder)}
    if info is None:
        raise nothing(kind)
    entries = info.get("entries") or []
    return {"title": info.get("title"), "folder": str(folder), "saved": sum(map(saved, entries)) + len(existing),
            "total": len(entries), "errors": log.errors}
