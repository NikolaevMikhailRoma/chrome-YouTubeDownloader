// Used by the background and the popup.
export const HOST = "com.nikolaev.youtube_downloader";
export const LABELS = { video: "Video", playlist: "Playlist", channel: "Channel" };
export const FINAL = ["done", "failed", "cancelled"];

// A queue item is a video, or a playlist or channel holding its videos
export const isGroup = (item) => Array.isArray(item.videos);

export function finished(item) {
  if (!isGroup(item)) return FINAL.includes(item.status);
  return item.status !== "listing" && item.videos.every((v) => FINAL.includes(v.status));
}

export function pageTitle(tab) {
  return tab.title?.replace(/ - YouTube$/, "") || tab.url;
}

// "45% · 2.3 MB/s" for a video's last progress message
export function progressText(progress) {
  if (!progress) return "starting…";
  if (progress.stage) return `${progress.stage}…`;
  return [`${progress.percent}%`, progress.speed && speed(progress.speed)].filter(Boolean).join(" · ");
}

// "12 of 598 saved · 3 downloading · 4.1 MB/s · 1 failed"
export function groupSummary(group) {
  if (group.status === "listing") return "listing videos…";
  if (group.status !== "ready") return group.error ? `failed: ${group.error}` : group.status;
  const count = (status) => group.videos.filter((v) => v.status === status).length;
  const running = group.videos.filter((v) => v.status === "active" && v.progress && !v.progress.stage);
  const total = running.reduce((sum, v) => sum + (v.progress.speed ?? 0), 0);
  const parts = [`${count("done")} of ${group.videos.length} saved`];
  if (count("active")) parts.push(`${count("active")} downloading`);
  if (total) parts.push(speed(total));
  for (const status of ["waiting", "failed", "cancelled"]) {
    if (count(status)) parts.push(`${count(status)} ${status}`);
  }
  return parts.join(" · ");
}

function speed(bytesPerSecond) {
  return bytesPerSecond >= 1e6 ? `${(bytesPerSecond / 1e6).toFixed(1)} MB/s` : `${Math.round(bytesPerSecond / 1e3)} KB/s`;
}
