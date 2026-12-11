# Changelog

All notable changes, newest first. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [0.1.1] — 2026-12-11

### Added
- The icon opens a menu: Download (Video, Playlist, Channel; grey when the page has none), Queue and Settings. A link to a video in a playlist can now save the whole playlist.
- Channels: the Videos tab of a channel, from the channel's page or any of its videos, into its own subfolder.
- Queue: downloads run one at a time, the same page can't be added twice. Each shows its progress (`12/598 · 45% · 2.3 MB/s`), also on the icon's tooltip; Cancel stops the running one. If Chrome closes during a download, the queue waits for Continue downloading.
- Terminal: `--kind video|playlist|channel`.

### Changed
- Settings moved from Options into the menu.

### Fixed
- Dubbed videos were saved with a dubbed track, often English, at Min quality: the original language now comes first at any quality.
- A private or deleted video stopped the rest of a playlist: it is now skipped, and the summary says how many were saved and what failed.
- A playlist downloaded again saved the same videos twice when their numbers had shifted: a video already in the folder, under any number, is skipped.

## [0.1.0] — 2026-12-02

### Added
- Chrome extension: click the toolbar icon or press ⌘⇧D (set once in `chrome://extensions/shortcuts`) on a YouTube page and the video goes straight into the download folder. A playlist page saves the whole playlist into its own subfolder. Progress on the icon, a notification when the video is saved or the download fails.
- Options (right-click the icon): the folder, `~/Downloads` by default, and video and audio quality, Max or Min, Max by default. Min video keeps the file small, for listening.

### Changed
- The terminal version shares the extension's code and `config.json`: `main.py URL …` or `main.py --file urls.txt`, with `--folder`, `--video` and `--audio`. They replace `--download-dir`, `--low-quality` and `--urls-file`; the browser for cookies and the update are set in `config.json`.
- yt-dlp updates itself at most once a day, before a download, instead of on every run.
