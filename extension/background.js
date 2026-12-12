// The download queue: up to PARALLEL videos at a time; a playlist or a channel is a group of its videos.
import { FINAL, HOST, LABELS, finished, groupSummary, isGroup, pageTitle, progressText } from "./shared.js";

const PARALLEL = 3;
const COLORS = { busy: "#1a73e8", done: "#188038", error: "#d93025", paused: "#5f6368" };
let state = { paused: false, items: [] };
const ports = new Map(); // video id -> the helper of that running download
let flash = null; // "done" or "error" on the icon for a few seconds after the queue ends
let flashTimer = null;
let saveTimer = null;
const ready = load();

async function load() {
  const { queue } = await chrome.storage.local.get("queue");
  if (queue) state = queue;
  // still active on load: the browser closed under them, so the queue waits for Continue downloading
  const interrupted = videos().filter(([v]) => v.status === "active");
  for (const [v] of interrupted) Object.assign(v, { status: "waiting", progress: null });
  state.paused ||= interrupted.length > 0;
  for (const group of state.items.filter((i) => i.status === "listing")) list(group);
  pump();
  render();
}

// [video, its group or null] for every video, in queue order
function videos() {
  return state.items.flatMap((i) => (isGroup(i) ? i.videos.map((v) => [v, i]) : [[i, null]]));
}

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  ready.then(() => handle(msg)).then(reply, (e) => reply({ error: e.message }));
  return true;
});

chrome.commands.onCommand.addListener(async (command, tab) => {
  if (command !== "download") return;
  await ready;
  try {
    const reply = await chrome.runtime.sendNativeMessage(HOST, { cmd: "targets", url: tab.url ?? "" });
    if (reply.type === "error") throw new Error(reply.text);
    if (!reply.default) throw new Error("Not a YouTube video, playlist or channel page");
    const added = add(reply.default, reply.targets[reply.default], pageTitle(tab));
    if (added.error) throw new Error(added.error);
  } catch (e) {
    notify("Not added", e.message);
  }
});

async function handle(msg) {
  if (msg.cmd === "add") return add(msg.kind, msg.url, msg.title);
  if (msg.cmd === "pickFolder") return pickFolder();
  if (msg.cmd === "cancel") cancel(msg.id);
  else if (msg.cmd === "remove") state.items = state.items.filter((i) => i.id !== msg.id || !finished(i));
  else if (msg.cmd === "clear") state.items = state.items.filter((i) => !finished(i));
  else if (msg.cmd === "continue") state.paused = false;
  else throw new Error(`unknown command ${msg.cmd}`);
  pump();
  render();
  return {};
}

function add(kind, url, title) {
  if (state.items.some((i) => i.kind === kind && i.url === url && !finished(i))) {
    return { error: "Already in the queue" };
  }
  const item = { id: crypto.randomUUID(), kind, url, title, status: "waiting" };
  if (kind !== "video") Object.assign(item, { status: "listing", videos: [] });
  state.items.push(item);
  if (isGroup(item)) list(item);
  pump();
  render();
  return {};
}

async function list(group) {
  try {
    const reply = await chrome.runtime.sendNativeMessage(HOST, { cmd: "entries", url: group.url, kind: group.kind });
    if (reply.type === "error") throw new Error(reply.text);
    if (group.status !== "listing") return; // cancelled meanwhile
    const videos = reply.videos.map((v) => ({ ...v, id: crypto.randomUUID(), status: "waiting" }));
    Object.assign(group, { status: "ready", title: reply.title, videos });
  } catch (e) {
    if (group.status !== "listing") return;
    Object.assign(group, { status: "failed", error: e.message });
    notify("Download failed", `${group.title}\n${e.message}`);
  }
  pump();
  render();
}

// a video, or every unfinished video of a group
function cancel(id) {
  const group = state.items.find((i) => i.id === id && isGroup(i));
  if (group?.status === "listing") group.status = "cancelled";
  for (const [v] of videos().filter(([v, g]) => (group ? g === group : v.id === id))) {
    if (FINAL.includes(v.status)) continue;
    // Chrome stops the helper when its port closes
    ports.get(v.id)?.disconnect();
    ports.delete(v.id);
    Object.assign(v, { status: "cancelled", progress: null });
  }
}

function pump() {
  if (state.paused) return;
  for (const [video, group] of videos()) {
    if (ports.size >= PARALLEL) return;
    if (video.status === "waiting") start(video, group);
  }
}

function start(item, group) {
  Object.assign(item, { status: "active", progress: null });
  const mine = chrome.runtime.connectNative(HOST);
  const live = () => ports.get(item.id) === mine;
  ports.set(item.id, mine);
  mine.onMessage.addListener((msg) => {
    if (!live()) return;
    if (msg.type === "progress") {
      item.progress = { percent: msg.percent, speed: msg.speed };
      if (msg.title) item.title = msg.title;
    } else if (msg.type === "stage") {
      item.progress = { ...item.progress, stage: msg.name };
    } else if (msg.type === "done") {
      return end(item, group, { status: "done", title: msg.title, folder: msg.folder, existing: msg.existing });
    } else if (msg.type === "error") {
      return end(item, group, { status: "failed", error: msg.text });
    }
    render();
  });
  mine.onDisconnect.addListener(() => {
    if (!live()) return;
    end(item, group, { status: "failed", error: chrome.runtime.lastError?.message ?? "The helper quit without an answer" });
  });
  chrome.storage.local.get(["folder", "video", "audio"]).then(({ folder, video, audio }) => {
    if (!live()) return;
    // null: the host takes the default from config.json
    mine.postMessage({ cmd: "download", url: item.url, folder: folder ?? null, video: video ?? null, audio: audio ?? null,
                       playlist: group && { title: group.title, number: item.number } });
  });
}

function end(item, group, changes) {
  ports.delete(item.id);
  Object.assign(item, { progress: null }, changes);
  // a group notifies once, when its last video ends
  if (!group) {
    if (item.status === "failed") notify("Download failed", `${item.title}\n${item.error}`);
    else notify("Saved", `${item.title}\n${item.folder}`);
  } else if (finished(group)) {
    notify(`${LABELS[group.kind]} done`, `${group.title}\n${groupSummary(group)}`);
  }
  flash = item.status === "done" ? "done" : "error";
  clearTimeout(flashTimer);
  flashTimer = setTimeout(() => { flash = null; render(); }, 5000);
  pump();
  render();
}

async function pickFolder() {
  // the folder dialog usually closes the popup, so the answer is stored here and errors are notified
  try {
    const reply = await chrome.runtime.sendNativeMessage(HOST, { cmd: "pick_folder" });
    if (reply.type === "error") throw new Error(reply.text);
    if (reply.type === "folder") await chrome.storage.local.set({ folder: reply.path });
  } catch (e) {
    notify("Folder not changed", e.message);
  }
  return {};
}

function render() {
  // progress comes several times a second per download, so storage is written at most every 300 ms
  saveTimer ??= setTimeout(() => {
    saveTimer = null;
    chrome.storage.local.set({ queue: state });
  }, 300);
  const all = videos();
  const active = all.filter(([v]) => v.status === "active");
  const waiting = all.filter(([v]) => v.status === "waiting").length;
  const more = waiting ? `\n${waiting} more in the queue` : "";
  if (active.length) {
    const p = active[0][0].progress;
    // one download shows its percent, several show how many run
    badge(active.length > 1 ? `${active.length}` : p && !p.stage ? `${p.percent}%` : "…", "busy");
    const lines = active.map(([v, g]) => `${g ? `${g.title} · ` : ""}${v.title}\n${progressText(v.progress)}`);
    chrome.action.setTitle({ title: lines.join("\n\n") + more });
  } else if (state.paused && waiting) {
    badge("❚❚", "paused");
    chrome.action.setTitle({ title: `Queue paused${more}` });
  } else {
    const listing = state.items.some((i) => i.status === "listing");
    if (listing) badge("…", "busy");
    else if (flash) badge(flash === "done" ? "✓" : "!", flash);
    else chrome.action.setBadgeText({ text: "" });
    chrome.action.setTitle({ title: listing ? "Listing videos…" : "YouTube Downloader" });
  }
}

function badge(text, kind) {
  chrome.action.setBadgeBackgroundColor({ color: COLORS[kind] });
  chrome.action.setBadgeText({ text });
}

function notify(title, message) {
  chrome.notifications.create({ type: "basic", iconUrl: "icons/icon128.png", title, message });
}
