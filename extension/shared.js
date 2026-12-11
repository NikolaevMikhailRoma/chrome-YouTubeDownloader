// Used by the background and the popup.
export const HOST = "com.nikolaev.youtube_downloader";
export const LABELS = { video: "Video", playlist: "Playlist", channel: "Channel" };

export function pageTitle(tab) {
  return tab.title?.replace(/ - YouTube$/, "") || tab.url;
}

// "12/598 · 45% · 2.3 MB/s" for a download's last progress message
export function progressText(progress) {
  if (!progress) return "starting…";
  const parts = progress.items ? [`${progress.item}/${progress.items}`] : [];
  if (progress.stage) parts.push(`${progress.stage}…`);
  else {
    parts.push(`${progress.percent}%`);
    if (progress.speed) parts.push(speed(progress.speed));
  }
  return parts.join(" · ");
}

function speed(bytesPerSecond) {
  return bytesPerSecond >= 1e6 ? `${(bytesPerSecond / 1e6).toFixed(1)} MB/s` : `${Math.round(bytesPerSecond / 1e3)} KB/s`;
}
