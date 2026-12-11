"""Download YouTube videos, playlists and channels from the terminal, with the extension's code and config.json.

    .venv/bin/python3 main.py URL [URL ...]
    .venv/bin/python3 main.py --file youtube_urls.txt               # one URL per line
    .venv/bin/python3 main.py URL --video min --audio max --folder ~/Movies
    .venv/bin/python3 main.py "https://www.youtube.com/watch?v=X&list=Y" --kind playlist

Defaults for the folder and the video and audio quality come from config.json; min video keeps the file small for
listening. Without --kind a video page saves that video, a playlist page the whole playlist and a channel page the
channel's videos; a playlist or a channel goes into its own subfolder, without the videos already there.
yt-dlp updates itself at most once per `yt_dlp_update_every_hours`. A failed URL, or a playlist video that can't be
downloaded, is reported and the rest go on; the exit code is 1 if any failed.
"""

import argparse
import sys

from downloader import KINDS, QUALITIES, default_kind, download, load_config


def show(event):
    if event["type"] == "stage":
        text = f"{event['name']}…"
    else:
        text = f"{event['percent']}%"
        if event.get("items"):
            text = f"{event['item']}/{event['items']} · {text}"
        if event["speed"]:
            text += f" · {event['speed'] / 1e6:.1f} MB/s"
    print(f"\r  {text:<32}", end="", flush=True)


def main():
    config = load_config()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("urls", nargs="*", metavar="URL")
    parser.add_argument("--file", help="text file with one URL per line")
    parser.add_argument("--folder", default=config["default_folder"])
    parser.add_argument("--video", choices=QUALITIES, default=config["video_quality"])
    parser.add_argument("--audio", choices=QUALITIES, default=config["audio_quality"])
    parser.add_argument("--kind", choices=KINDS, help="what to save from each page; by default as the shortcut does")
    args = parser.parse_args()

    urls = list(args.urls)
    if args.file:
        with open(args.file, encoding="utf-8") as f:
            urls += [line.strip() for line in f if line.strip()]
    if not urls:
        parser.error("give URLs or --file")

    failed = 0
    for i, url in enumerate(urls, 1):
        print(f"[{i}/{len(urls)}] {url}")
        try:
            result = download(url, args.kind or default_kind(url), args.folder, args.video, args.audio, config, show)
            print(f"\r  saved: {result['title']} -> {result['folder']}")
            if "total" in result:
                print(f"  {result['saved']} of {result['total']} videos on disk")
                for error in result["errors"]:
                    print(f"  failed: {error}")
                failed += bool(result["errors"])
        except Exception as e:
            failed += 1
            print(f"\r  failed: {e}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
