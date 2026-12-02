# Changelog

All notable changes, newest first. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.1.0] — 2026-12-02

### Added
- Chrome extension: click the toolbar icon or press ⌘⇧D (set once in `chrome://extensions/shortcuts`) on a YouTube page and the video goes straight into the download folder. A playlist page saves the whole playlist into its own subfolder. Progress on the icon, a notification when the video is saved or the download fails.
- Options (right-click the icon): the folder, `~/Downloads` by default, and video and audio quality, Max or Min, Max by default. Min video keeps the file small, for listening.

### Changed
- The terminal version shares the extension's code and `config.json`: `main.py URL …` or `main.py --file urls.txt`, with `--folder`, `--video` and `--audio`. They replace `--download-dir`, `--low-quality` and `--urls-file`; the browser for cookies and the update are set in `config.json`.
- yt-dlp updates itself at most once a day, before a download, instead of on every run.
