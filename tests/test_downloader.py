import json
import os
import re
import stat
import struct
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
import downloader  # noqa: E402


W = "https://www.youtube.com/watch?v=jNQXAC9IVRw"
PL = "https://www.youtube.com/playlist?list=PL123"
SHORT = "https://www.youtube.com/shorts/abc"


@pytest.mark.parametrize("url, found", [
    (W + "&list=PL123&index=2", {"video": W, "playlist": PL, "channel": W}),
    ("https://youtu.be/jNQXAC9IVRw?list=PL123", {"video": W, "playlist": PL, "channel": W}),
    (SHORT, {"video": SHORT, "channel": SHORT}),
    (PL, {"playlist": PL}),
    ("https://www.youtube.com/@channel/shorts", {"channel": "https://www.youtube.com/@channel/videos"}),
    ("https://www.youtube.com/results?search_query=x&list=PL123", {}),
    ("https://example.com/watch?v=abc", {}),
    ("", {}),
])
def test_targets(url, found):
    assert downloader.targets(url) == found


def test_already_saved_ignores_the_number(tmp_path):
    (tmp_path / "012_Node.js？.mp4").touch()
    assert downloader.already_saved(tmp_path / "007_Node.js？.NA")
    assert not downloader.already_saved(tmp_path / "007_Node.NA")


def test_format_sort_rejects_unknown_quality():
    with pytest.raises(ValueError, match="audio quality must be max or min, not 'best'"):
        downloader.format_sort("max", "best")


def fmt(format_id, **fields):
    return {"format_id": format_id, "url": f"https://example.com/{format_id}", "protocol": "https", **fields}


# A dubbed video: the smallest stream carries the dub, and so does the smallest audio track
DUBBED = [
    fmt("91", ext="mp4", vcodec="avc1", acodec="mp4a", height=144, language="en"),
    fmt("133", ext="mp4", vcodec="avc1", acodec="none", height=240),
    fmt("137", ext="mp4", vcodec="avc1", acodec="none", height=1080),
    fmt("139-0", ext="m4a", vcodec="none", acodec="mp4a", abr=40, language="en", language_preference=5),
    fmt("139-1", ext="m4a", vcodec="none", acodec="mp4a", abr=48, language="ru", language_preference=10),
    fmt("140-1", ext="m4a", vcodec="none", acodec="mp4a", abr=129, language="ru", language_preference=10),
]


@pytest.mark.parametrize("video, audio, chosen", [("min", "max", ["133", "140-1"]), ("max", "min", ["137", "139-1"])])
def test_original_audio_at_min_quality(video, audio, chosen):
    import yt_dlp
    params = {"format": downloader.FORMAT, "format_sort": downloader.format_sort(video, audio), "quiet": True}
    info = {"id": "x", "title": "x", "extractor": "test", "extractor_key": "Test", "webpage_url": "https://x",
            "formats": [dict(f) for f in DUBBED]}
    with yt_dlp.YoutubeDL(params) as ydl:
        result = ydl.process_ie_result(info, download=False)
    assert [f["format_id"] for f in result["requested_formats"]] == chosen


def run(script, home, *args, stdin=b""):
    return subprocess.run([sys.executable, str(REPO / script), *args], input=stdin, capture_output=True,
                          env={**os.environ, "HOME": str(home)}, timeout=30)


def ask(home, msg):
    data = json.dumps(msg).encode()
    out = run("host.py", home, stdin=struct.pack("=I", len(data)) + data).stdout
    replies = []
    while out:
        (size,) = struct.unpack("=I", out[:4])
        replies.append(json.loads(out[4:4 + size]))
        out = out[4 + size:]
    return replies


def test_host_config(tmp_path):
    config = downloader.load_config()
    assert ask(tmp_path, {"cmd": "config"}) == [{"type": "config", "folder": config["default_folder"],
                                                 "video": config["video_quality"], "audio": config["audio_quality"]}]


def test_host_targets(tmp_path):
    msg = {"cmd": "targets", "url": "https://www.youtube.com/watch?v=jNQXAC9IVRw&list=PL123"}
    assert ask(tmp_path, msg) == [{"type": "targets", "targets": {"video": W, "playlist": PL, "channel": W},
                                   "default": "video"}]


def test_host_not_youtube_is_an_error_and_logged(tmp_path):
    msg = {"cmd": "download", "url": "https://example.com/", "kind": "video", "folder": str(tmp_path)}
    assert ask(tmp_path, msg) == [{"type": "error", "text": "Not a YouTube video, playlist or channel page"}]
    assert "example.com" in (tmp_path / "Library/Logs/YouTubeDownloader.log").read_text()


def test_host_missing_folder(tmp_path):
    missing = tmp_path / "nope"
    msg = {"cmd": "download", "url": "https://youtu.be/jNQXAC9IVRw", "kind": "video", "folder": str(missing)}
    assert ask(tmp_path, msg) == [{"type": "error", "text": f"Folder not found: {missing}"}]


def test_host_bad_quality(tmp_path):
    msg = {"cmd": "download", "url": "https://youtu.be/jNQXAC9IVRw", "kind": "video", "folder": str(tmp_path),
           "video": "best"}
    assert ask(tmp_path, msg) == [{"type": "error", "text": "video quality must be max or min, not 'best'"}]


def test_host_kind_the_page_lacks(tmp_path):
    msg = {"cmd": "download", "url": "https://youtu.be/jNQXAC9IVRw", "kind": "playlist", "folder": str(tmp_path)}
    assert ask(tmp_path, msg) == [{"type": "error", "text": "This page has no playlist to download"}]


def test_host_unknown_command(tmp_path):
    assert ask(tmp_path, {"cmd": "nope"}) == [{"type": "error", "text": "unknown command 'nope'"}]


def test_install_and_uninstall(tmp_path):
    assert run("install_host.py", tmp_path).returncode == 0
    target = tmp_path / "Library/Application Support/Google/Chrome/NativeMessagingHosts/com.nikolaev.youtube_downloader.json"
    launcher = tmp_path / "Library/Application Support/YouTubeDownloader/run_host.sh"
    manifest = json.loads(target.read_text())
    assert manifest["path"] == str(launcher)
    assert re.fullmatch(r"chrome-extension://[a-p]{32}/", manifest["allowed_origins"][0])
    assert launcher.stat().st_mode & stat.S_IXUSR
    assert str(REPO / "host.py") in launcher.read_text()

    assert run("install_host.py", tmp_path, "--uninstall").returncode == 0
    assert not target.exists() and not launcher.exists()


def test_main_reports_failed_url_and_exits_1(tmp_path):
    urls = tmp_path / "urls.txt"
    urls.write_text("https://example.com/\n\n")
    result = run("main.py", tmp_path, "--file", str(urls), "--folder", str(tmp_path))
    assert result.returncode == 1
    assert "failed: Not a YouTube video, playlist or channel page" in result.stdout.decode()


def test_main_needs_urls(tmp_path):
    assert run("main.py", tmp_path).returncode == 2
