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


@pytest.mark.parametrize("url, kind", [
    ("https://www.youtube.com/watch?v=jNQXAC9IVRw", "video"),
    ("https://www.youtube.com/watch?v=jNQXAC9IVRw&list=PL123&index=2", "video"),
    ("https://m.youtube.com/watch?v=jNQXAC9IVRw", "video"),
    ("https://youtu.be/jNQXAC9IVRw?si=x", "video"),
    ("https://www.youtube.com/shorts/abc_DEF-1", "video"),
    ("https://www.youtube.com/live/abc", "video"),
    ("https://www.youtube.com/playlist?list=PL123", "playlist"),
    ("https://www.youtube.com/", None),
    ("https://www.youtube.com/@channel", None),
    ("https://www.youtube.com/watch", None),
    ("https://youtu.be/", None),
    ("https://example.com/watch?v=abc", None),
    ("chrome://newtab/", None),
    ("", None),
])
def test_classify(url, kind):
    assert downloader.classify(url) == kind


@pytest.mark.parametrize("video, audio, spec", [
    ("max", "max", "bv*+ba/b"),
    ("min", "max", "wv*+ba/w"),
    ("max", "min", "bv*+wa/b"),
    ("min", "min", "wv*+wa/w"),
])
def test_format_spec(video, audio, spec):
    assert downloader.format_spec(video, audio) == spec


def test_format_spec_rejects_unknown_quality():
    with pytest.raises(ValueError, match="audio quality must be max or min, not 'best'"):
        downloader.format_spec("max", "best")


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


def test_host_not_youtube_is_an_error_and_logged(tmp_path):
    msg = {"cmd": "download", "url": "https://example.com/", "folder": str(tmp_path)}
    assert ask(tmp_path, msg) == [{"type": "error", "text": "Not a YouTube video or playlist page"}]
    assert "example.com" in (tmp_path / "Library/Logs/YouTubeDownloader.log").read_text()


def test_host_missing_folder(tmp_path):
    missing = tmp_path / "nope"
    msg = {"cmd": "download", "url": "https://youtu.be/jNQXAC9IVRw", "folder": str(missing)}
    assert ask(tmp_path, msg) == [{"type": "error", "text": f"Folder not found: {missing}"}]


def test_host_bad_quality(tmp_path):
    msg = {"cmd": "download", "url": "https://youtu.be/jNQXAC9IVRw", "folder": str(tmp_path), "video": "best"}
    assert ask(tmp_path, msg) == [{"type": "error", "text": "video quality must be max or min, not 'best'"}]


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
    assert "failed: Not a YouTube video or playlist page" in result.stdout.decode()


def test_main_needs_urls(tmp_path):
    assert run("main.py", tmp_path).returncode == 2
