# <img src="extension/icons/icon128.png" width="36" align="top" alt=""> YouTube Downloader

![macOS](https://img.shields.io/badge/macOS-Apple%20Silicon-black?logo=apple)
![Chrome MV3](https://img.shields.io/badge/Chrome-MV3-4285F4?logo=googlechrome&logoColor=white)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![yt-dlp](https://img.shields.io/badge/yt--dlp-latest-red)
[![License](https://img.shields.io/github/license/NikolaevMikhailRoma/chrome-YouTubeDownloader)](LICENSE)
[![Release](https://img.shields.io/github/v/release/NikolaevMikhailRoma/chrome-YouTubeDownloader)](https://github.com/NikolaevMikhailRoma/chrome-YouTubeDownloader/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/NikolaevMikhailRoma/chrome-YouTubeDownloader/total)](https://github.com/NikolaevMikhailRoma/chrome-YouTubeDownloader/releases)

Chrome extension that downloads YouTube videos.

## Install chrome extension

```sh
git clone https://github.com/NikolaevMikhailRoma/chrome-YouTubeDownloader.git
cd chrome-YouTubeDownloader && ./install.sh
```

Then `chrome://extensions` → Developer mode → Load unpacked → `extension/`.

## Settings

Right-click the icon → Options. Defaults: shortcut ⌘⇧D (set it once in `chrome://extensions/shortcuts`, Chrome won't assign its own shortcut automatically), folder `~/Downloads`, video and audio quality Max; Min video keeps the file small, for listening. yt-dlp updates itself once a day. All defaults are in [config.json](config.json).

## Terminal

```sh
.venv/bin/python3 main.py URL [URL ...]     # or --file urls.txt; more in main.py
```
