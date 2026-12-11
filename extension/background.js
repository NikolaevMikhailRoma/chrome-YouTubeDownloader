// The download queue: one download at a time, kept in storage so the popup can show it.
import { HOST, pageTitle, progressText } from "./shared.js";

const COLORS = { busy: "#1a73e8", done: "#188038", error: "#d93025", paused: "#5f6368" };
const FINISHED = ["done", "failed", "cancelled"];
let state = { paused: false, items: [] };
let port = null; // the helper of the running download
let flash = null; // "done" or "error" on the icon for a few seconds after the queue ends
let flashTimer = null;
const ready = load();

async function load() {
  const { queue } = await chrome.storage.local.get("queue");
  if (queue) state = queue;
  // still active on load: the browser closed under it, so the queue waits for Continue downloading
  const interrupted = state.items.find((i) => i.status === "active");
  if (interrupted) Object.assign(interrupted, { status: "waiting", progress: null });
  state.paused ||= Boolean(interrupted);
  pump();
  render();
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
  else if (msg.cmd === "remove") state.items = state.items.filter((i) => i.id !== msg.id || i.status === "active");
  else if (msg.cmd === "clear") state.items = state.items.filter((i) => !FINISHED.includes(i.status));
  else if (msg.cmd === "continue") state.paused = false;
  else throw new Error(`unknown command ${msg.cmd}`);
  pump();
  render();
  return {};
}

function add(kind, url, title) {
  if (state.items.some((i) => i.kind === kind && i.url === url && !FINISHED.includes(i.status))) {
    return { error: "Already in the queue" };
  }
  state.items.push({ id: crypto.randomUUID(), kind, url, title, status: "waiting" });
  pump();
  render();
  return {};
}

function cancel(id) {
  const item = state.items.find((i) => i.id === id && i.status === "active");
  if (!item) return;
  // Chrome stops the helper when its port closes
  port.disconnect();
  port = null;
  Object.assign(item, { status: "cancelled", progress: null });
}

function pump() {
  if (state.paused || port) return;
  const item = state.items.find((i) => i.status === "waiting");
  if (item) start(item);
}

function start(item) {
  Object.assign(item, { status: "active", progress: null });
  const mine = (port = chrome.runtime.connectNative(HOST));
  mine.onMessage.addListener((msg) => {
    if (port !== mine) return;
    if (msg.type === "progress") {
      item.progress = { percent: msg.percent, speed: msg.speed, item: msg.item, items: msg.items };
      if (msg.title) item.title = msg.title;
    } else if (msg.type === "stage") {
      item.progress = { ...item.progress, stage: msg.name };
    } else if (msg.type === "done") {
      const result = { folder: msg.folder, saved: msg.saved, total: msg.total, errors: msg.errors ?? [] };
      return end(item, { status: "done", title: msg.title, result });
    } else if (msg.type === "error") {
      return end(item, { status: "failed", error: msg.text });
    }
    render();
  });
  mine.onDisconnect.addListener(() => {
    if (port !== mine) return;
    end(item, { status: "failed", error: chrome.runtime.lastError?.message ?? "The helper quit without an answer" });
  });
  chrome.storage.local.get(["folder", "video", "audio"]).then(({ folder, video, audio }) => {
    // null: the host takes the default from config.json
    if (port === mine) {
      mine.postMessage({ cmd: "download", url: item.url, kind: item.kind,
                         folder: folder ?? null, video: video ?? null, audio: audio ?? null });
    }
  });
}

function end(item, changes) {
  port = null;
  Object.assign(item, { progress: null }, changes);
  const errors = item.result?.errors ?? [];
  if (item.status === "failed") notify("Download failed", `${item.title}\n${item.error}`);
  else if (errors.length) {
    notify(`Saved ${item.result.saved} of ${item.result.total}`, `${item.title}\n${errors.length} failed, first: ${errors[0]}`);
  } else notify("Saved", `${item.title}\n${item.result.folder}`);
  flash = item.status === "done" && !errors.length ? "done" : "error";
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
  chrome.storage.local.set({ queue: state });
  const active = state.items.find((i) => i.status === "active");
  const waiting = state.items.filter((i) => i.status === "waiting").length;
  const more = waiting ? `\n${waiting} more in the queue` : "";
  if (active) {
    const p = active.progress;
    badge(p && !p.stage ? `${p.percent}%` : "…", "busy");
    chrome.action.setTitle({ title: `${active.title}\n${progressText(p)}${more}` });
  } else if (state.paused && waiting) {
    badge("❚❚", "paused");
    chrome.action.setTitle({ title: `Queue paused${more}` });
  } else {
    if (flash) badge(flash === "done" ? "✓" : "!", flash);
    else chrome.action.setBadgeText({ text: "" });
    chrome.action.setTitle({ title: "YouTube Downloader" });
  }
}

function badge(text, kind) {
  chrome.action.setBadgeBackgroundColor({ color: COLORS[kind] });
  chrome.action.setBadgeText({ text });
}

function notify(title, message) {
  chrome.notifications.create({ type: "basic", iconUrl: "icons/icon128.png", title, message });
}
