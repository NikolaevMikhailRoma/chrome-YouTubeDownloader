Put one URL per line in `youtube_urls.txt`, then run `python main.py`.
Videos are saved into `vidoses/` (playlists get their own subdirectory).

# Installation

First launch:
```bash
git clone https://github.com/NikolaevMikhailRoma/youtube_downloader.git
cd youtube_downloader
brew install python@3.12 ffmpeg git deno
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

Subsequent launches:
```bash
source .venv/bin/activate
python main.py
```

# Usage

```bash
python main.py [options]
```

Options:
- `--low-quality` — cap at 360p (default: best available)
- `--urls-file PATH` — URL list file (default: `youtube_urls.txt`)
- `--download-dir PATH` — output directory (default: `vidoses`)
- `--cookies-from-browser NAME` — use browser cookies for age-restricted /
  login-required videos. Valid: `chrome`, `firefox`, `safari`, `edge`, `brave`,
  `opera`, `vivaldi`, `chromium`, `whale`. Browser must be logged into YouTube
  with an age-verified account. macOS may prompt for keychain access — click
  "Always Allow" to avoid repeat prompts.
- `--skip-update` — skip the automatic `pip install -U yt-dlp[default]`
  at startup.

Example — age-restricted videos using Chrome cookies:
```bash
python main.py --cookies-from-browser chrome
```

# Requirements

`deno` (or `node`/`bun`/`qjs`) must be on PATH — modern yt-dlp uses a
JavaScript runtime to solve YouTube signature challenges. Without one,
downloads fail with "Requested format is not available".

# If something breaks

Install Homebrew if not present:
```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```
