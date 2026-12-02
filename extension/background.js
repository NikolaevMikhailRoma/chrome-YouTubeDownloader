const HOST = "com.nikolaev.youtube_downloader";
const COLORS = { busy: "#1a73e8", done: "#188038", error: "#d93025" };
let active = 0;

chrome.action.onClicked.addListener(start);
chrome.commands.onCommand.addListener((command, tab) => {
  if (command === "download") start(tab);
});

async function start(tab) {
  const { folder, video, audio } = await chrome.storage.local.get(["folder", "video", "audio"]);
  const port = chrome.runtime.connectNative(HOST);
  let open = true;
  active += 1;
  badge("…", "busy");

  const finish = (kind, title, message) => {
    if (!open) return;
    open = false;
    active -= 1;
    badge(kind === "done" ? "✓" : "!", kind);
    chrome.notifications.create({ type: "basic", iconUrl: "icons/icon128.png", title, message });
    setTimeout(() => { if (active === 0) chrome.action.setBadgeText({ text: "" }); }, 5000);
  };

  port.onMessage.addListener((msg) => {
    if (msg.type === "progress") badge(`${msg.percent}%`, "busy");
    else if (msg.type === "stage") badge("…", "busy");
    else if (msg.type === "done") finish("done", "Saved", `${msg.title}\n${msg.folder}`);
    else if (msg.type === "error") finish("error", "Download failed", msg.text);
  });
  port.onDisconnect.addListener(() => {
    finish("error", "Download failed", chrome.runtime.lastError?.message ?? "The helper quit without an answer");
  });
  // null: the host takes the default from config.json
  port.postMessage({ cmd: "download", url: tab.url ?? "", folder: folder ?? null, video: video ?? null, audio: audio ?? null });
}

function badge(text, kind) {
  chrome.action.setBadgeBackgroundColor({ color: COLORS[kind] });
  chrome.action.setBadgeText({ text });
}
