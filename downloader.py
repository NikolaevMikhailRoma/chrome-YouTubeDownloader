"""Shared by the extension's host and the terminal: which URLs, which formats, the yt-dlp update and the download.

    download("https://youtu.be/jNQXAC9IVRw", "video", "~/Downloads", "max", "max", load_config(), print)
"""

import fcntl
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
UPDATE_LOCK = APP_DIR / "yt-dlp-update.lock"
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
    UPDATE_STAMP.touch()


def target(url, kind):
    """The URL to save for kind, or ValueError: target("https://youtu.be/X", "video") == "https://www.youtube.com/watch?v=X"."""
    found = targets(url) if isinstance(url, str) else {}
    if not found:
        raise ValueError("Not a YouTube video, playlist or channel page")
    if kind not in found:
        raise ValueError(f"This page has no {kind} to download")
    return found[kind]


def ytdlp_options(config):
    return {"js_runtimes": {"node": {"path": config["node"]}}, "cookiesfrombrowser": (config["cookies_from_browser"],),
            "quiet": True, "noprogress": True}


def entries(url, kind, config):
    """A playlist's or a channel's videos in order, numbered for the file names.

        entries(url, "playlist", load_config()) == {"title": "Знай", "videos": [{"url", "title", "number": "001"}, ...]}
    """
    if kind not in ("playlist", "channel"):
        raise ValueError(f"Only a playlist or a channel has videos to list, not {kind!r}")
    url = target(url, kind)
    import yt_dlp

    with yt_dlp.YoutubeDL({**ytdlp_options(config), "extract_flat": "in_playlist"}) as ydl:
        if kind == "channel" and "video" in targets(url):
            url = ydl.extract_info(url, download=False, process=False)["channel_url"] + "/videos"
        info = ydl.extract_info(url, download=False)
    videos = info.get("entries") or []
    width = len(str(len(videos)))
    return {"title": info["title"], "videos": [{"url": v["url"], "title": v.get("title") or v["id"],
                                                "number": str(n).zfill(width)} for n, v in enumerate(videos, 1)]}


def download(url, folder, video, audio, config, on_event, playlist):
    """Save one video into `folder`; on_event gets stage and progress dicts. A playlist's video, with
    playlist={"title", "number"}, goes into the playlist's subfolder, unless it is there under any number.

        download("https://youtu.be/jNQXAC9IVRw", "~/Downloads", "max", "max", load_config(), print, None)
    """
    url = target(url, "video")
    folder = Path(folder).expanduser()
    if not folder.is_dir():
        raise ValueError(f"Folder not found: {folder}")
    sort = format_sort(video, audio)
    for tool in ("ffmpeg", "node"):
        if not Path(config[tool]).is_file():
            raise ValueError(f"{tool} not found at {config[tool]}, see config.json")

    APP_DIR.mkdir(parents=True, exist_ok=True)
    # downloads run in parallel: one updates yt-dlp, the others wait for it and find the update done
    with open(UPDATE_LOCK, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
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
                on_event({"type": "progress", "percent": percent, "speed": d.get("speed"),
                          "title": d["info_dict"].get("title")})

    def on_postprocess(d):
        if d["status"] == "started":
            on_event({"type": "stage", "name": "converting"})

    def skip_saved(info, *, incomplete):
        if not already_saved(Path(ydl.prepare_filename(info))):
            return None
        existing.append(info.get("title"))
        return "already in the folder"

    if playlist:
        folder /= yt_dlp.utils.sanitize_filename(playlist["title"])  # cleaned as yt-dlp cleans file names
        template = f"{playlist['number']}_%(title)s.%(ext)s"
    else:
        template = "%(title)s.%(ext)s"
    opts = {
        **ytdlp_options(config),
        "format": FORMAT,
        "format_sort": sort,
        "merge_output_format": "mp4",
        "postprocessors": [{"key": "FFmpegVideoConvertor", "preferedformat": "mp4"}],
        # % in a folder name would start a template field
        "outtmpl": str(folder).replace("%", "%%") + "/" + template,
        "noplaylist": True,
        "ffmpeg_location": config["ffmpeg"],
        "match_filter": skip_saved if playlist else None,
        "progress_hooks": [on_progress],
        "postprocessor_hooks": [on_postprocess],
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
    return {"title": info.get("title"), "folder": str(folder), "existing": bool(existing)}
