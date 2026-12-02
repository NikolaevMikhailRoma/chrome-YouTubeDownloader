"""Download YouTube videos and playlists from the terminal, with the extension's code and config.json.

    .venv/bin/python3 main.py URL [URL ...]
    .venv/bin/python3 main.py --file youtube_urls.txt               # one URL per line
    .venv/bin/python3 main.py URL --video min --audio max --folder ~/Movies

Defaults for the folder and the video and audio quality come from config.json; min video keeps the file small for
listening. A playlist page saves the whole playlist into its own subfolder, a video page only that video.
yt-dlp updates itself at most once per `yt_dlp_update_every_hours`. A failed URL is reported and the rest go on;
the exit code is 1 if any failed.
"""

import argparse
import sys

from downloader import QUALITIES, download, load_config


def show(event):
    text = f"{event['percent']}%" if event["type"] == "progress" else f"{event['name']}…"
    print(f"\r  {text:<12}", end="", flush=True)


def main():
    config = load_config()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("urls", nargs="*", metavar="URL")
    parser.add_argument("--file", help="text file with one URL per line")
    parser.add_argument("--folder", default=config["default_folder"])
    parser.add_argument("--video", choices=QUALITIES, default=config["video_quality"])
    parser.add_argument("--audio", choices=QUALITIES, default=config["audio_quality"])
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
            result = download(url, args.folder, args.video, args.audio, config, show)
            print(f"\r  saved: {result['title']} -> {result['folder']}")
        except Exception as e:
            failed += 1
            print(f"\r  failed: {e}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
