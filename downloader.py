"""YouTube downloader backed by yt-dlp.

Reads URLs from a text file and saves videos into a target directory.
Public videos work out of the box; for age-restricted or login-required
videos pass `cookies_from_browser='chrome'` (or another browser). The
browser must be logged into YouTube with an age-verified account.

Requires a JavaScript runtime on PATH (deno / node / bun / qjs) — yt-dlp
uses it to solve YouTube signature and "n" challenges. On macOS:
`brew install deno`.
"""
import os
import shutil

import yt_dlp


# (binary on PATH, yt-dlp runtime key). Order matches yt-dlp's preference.
_JS_RUNTIMES = (("deno", "deno"), ("node", "node"), ("bun", "bun"), ("qjs", "quickjs"))


class _Logger:
    def __init__(self):
        self._merge_announced = False

    def debug(self, msg):
        if "has already been downloaded" in msg:
            print("  File already downloaded.")
        elif msg.startswith("[Merger]"):
            self._announce_merge()

    def info(self, msg):
        if msg.startswith("[Merger]"):
            self._announce_merge()

    def warning(self, msg):
        pass

    def error(self, msg):
        print(msg)

    def _announce_merge(self):
        if not self._merge_announced:
            print("  Converting to mp4...")
            self._merge_announced = True


def _js_runtime():
    for binary, name in _JS_RUNTIMES:
        if shutil.which(binary):
            return {name: {}}
    return None


def _progress_hook(file_num, total_files, is_playlist):
    state = {"index": 0, "announced": False}

    def hook(d):
        if d["status"] == "downloading":
            idx = d.get("info_dict", {}).get("playlist_index", 1)
            if idx != state["index"]:
                state["index"] = idx
                state["announced"] = False
            if not state["announced"]:
                name = os.path.basename(d["info_dict"].get("_filename", ""))
                head = f"File {file_num}/{total_files}"
                tail = f" - Video {idx}: {name}" if is_playlist else f": {name}"
                print(head + tail)
                state["announced"] = True
            pct = d.get("_percent_str", "---.-%").strip()
            speed = d.get("_speed_str", "----.-B/s").strip()
            eta = d.get("_eta_str", "N/A").strip()
            print(f"  Downloading: {pct} at {speed} ETA: {eta}   ", end="\r")
        elif d["status"] == "finished":
            elapsed = d.get("elapsed")
            if elapsed:
                m, s = divmod(int(elapsed), 60)
                print(f"\n  Download finished in {m}m {s}s.")

    return hook


def _is_playlist(url):
    return "playlist" in url or "list=" in url


def _playlist_title(url, browser=None):
    opts = {"quiet": True, "no_warnings": True, "extract_flat": True}
    if browser:
        opts["cookiesfrombrowser"] = (browser,)
    with yt_dlp.YoutubeDL(opts) as ydl:
        try:
            info = ydl.extract_info(url, download=False)
            return info.get("title", "Unknown_Playlist").replace("/", "_").replace("\\", "_")
        except Exception:
            return "Unknown_Playlist"


def _read_urls(path):
    try:
        with open(path) as f:
            return [line.strip() for line in f if line.strip()]
    except FileNotFoundError:
        print(f"Error: File '{path}' not found. Please create it and add video URLs.")
        return []


def _download_video(url, out_dir, low_quality, file_num, total, browser):
    fmt = "bv*[height<=360]+ba/b[height<=360]" if low_quality else "bv*+ba/b"
    is_list = _is_playlist(url)

    if is_list:
        title = _playlist_title(url, browser)
        out_dir = os.path.join(out_dir, title)
        os.makedirs(out_dir, exist_ok=True)
        print(f"📁 Working with playlist: {title}")

    outtmpl = os.path.join(
        out_dir,
        "%(playlist_index)s_%(title)s.%(ext)s" if is_list else "%(title)s.%(ext)s",
    )

    opts = {
        "format": fmt,
        "outtmpl": outtmpl,
        "merge_output_format": "mp4",
        "postprocessors": [{"key": "FFmpegVideoConvertor", "preferedformat": "mp4"}],
        "noplaylist": not is_list,
        "logger": _Logger(),
        "progress_hooks": [_progress_hook(file_num, total, is_list)],
        "no_warnings": True,
        "noprogress": True,
    }
    js = _js_runtime()
    if js:
        opts["js_runtimes"] = js
    if browser:
        opts["cookiesfrombrowser"] = (browser,)

    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([url])


def run_downloader(
    low_quality: bool = False,
    urls_file: str = "youtube_urls.txt",
    download_dir: str = "vidoses",
    cookies_from_browser: str | None = None,
):
    """Download YouTube videos listed in `urls_file` into `download_dir`.

    :param cookies_from_browser: None for public videos; otherwise the browser
        name to pull cookies from (chrome, firefox, safari, edge, brave, opera,
        vivaldi, chromium, whale). The browser must be logged into YouTube.
    """
    urls = _read_urls(urls_file)
    if not urls:
        return

    os.makedirs(download_dir, exist_ok=True)

    for i, url in enumerate(urls):
        print(f"Downloading: {url}")
        try:
            _download_video(url, download_dir, low_quality, i + 1, len(urls), cookies_from_browser)
        except Exception as e:
            print(f"Failed to download {url}. Error: {e}")

    print("\nDownload finished!")
