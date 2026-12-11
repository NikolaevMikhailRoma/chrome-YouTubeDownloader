// The menu on the toolbar icon: download this page, the queue, the settings.
import { HOST, LABELS, pageTitle, progressText } from "./shared.js";

const $ = (id) => document.getElementById(id);
const all = (selector) => document.querySelectorAll(selector);
let tab = null;
let targets = {};

function show(view) {
  for (const id of ["menu", "queue", "settings"]) $(id).hidden = id !== view;
  if (view === "settings") loadSettings();
}
for (const b of all(".nav")) b.onclick = () => show(b.dataset.view);
for (const b of all(".back")) b.onclick = () => show("menu");

async function ask(msg) {
  const reply = await chrome.runtime.sendNativeMessage(HOST, msg);
  if (reply.type === "error") throw new Error(reply.text);
  return reply;
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = text;
  return node;
}

// Download

async function loadTargets() {
  [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  try {
    targets = (await ask({ cmd: "targets", url: tab?.url ?? "" })).targets;
  } catch (e) {
    $("note").textContent = e.message;
    return;
  }
  for (const b of all(".kind")) b.disabled = !targets[b.dataset.kind];
  if (!Object.keys(targets).length) $("note").textContent = "Open a YouTube video, playlist or channel.";
}

for (const b of all(".kind")) {
  b.onclick = async () => {
    const kind = b.dataset.kind;
    const reply = await chrome.runtime.sendMessage({ cmd: "add", kind, url: targets[kind], title: pageTitle(tab) });
    if (reply.error) $("note").textContent = reply.error;
    else show("queue");
  };
}

// Queue

function renderQueue({ paused, items }) {
  const left = items.filter((i) => i.status === "active" || i.status === "waiting").length;
  $("count").textContent = left ? `(${left})` : "";
  $("continue").hidden = !(paused && items.some((i) => i.status === "waiting"));
  $("empty").hidden = items.length > 0;
  $("clear").hidden = !items.some((i) => ["done", "failed", "cancelled"].includes(i.status));
  $("items").replaceChildren(...items.map(row));
}

function row(item) {
  const errors = item.result?.errors ?? [];
  const li = el("li", errors.length ? "warn" : item.status);
  const active = item.status === "active";
  const button = el("button", "", active ? "Cancel" : "✕");
  button.title = active ? "Stop this download" : "Remove from the queue";
  button.onclick = () => chrome.runtime.sendMessage({ cmd: active ? "cancel" : "remove", id: item.id });
  li.append(el("div", "name", `${LABELS[item.kind]} · ${item.title}`), button, el("div", "status", statusText(item)));
  if (errors.length) {
    const details = el("details", "", "");
    details.append(el("summary", "", "What failed"), ...errors.map((e) => el("div", "", e)));
    li.append(details);
  }
  return li;
}

function statusText(item) {
  if (item.status === "active") return progressText(item.progress);
  if (item.status === "failed") return `failed: ${item.error}`;
  if (item.status !== "done") return item.status;
  const { saved, total, errors } = item.result;
  if (total == null) return "saved";
  return `saved ${saved} of ${total}` + (errors.length ? ` · ${errors.length} failed` : "");
}

$("continue").onclick = () => chrome.runtime.sendMessage({ cmd: "continue" });
$("clear").onclick = () => chrome.runtime.sendMessage({ cmd: "clear" });

// Settings

async function loadSettings() {
  const saved = await chrome.storage.local.get(["folder", "video", "audio"]);
  let defaults;
  try {
    defaults = await ask({ cmd: "config" });
  } catch (e) {
    $("error").textContent = e.message;
    return;
  }
  $("folder").textContent = saved.folder ?? defaults.folder;
  $("video").value = saved.video ?? defaults.video;
  $("audio").value = saved.audio ?? defaults.audio;
}

$("choose").onclick = () => chrome.runtime.sendMessage({ cmd: "pickFolder" });
for (const id of ["video", "audio"]) {
  $(id).onchange = () => chrome.storage.local.set({ [id]: $(id).value });
}
$("shortcuts").onclick = (e) => {
  e.preventDefault();
  chrome.tabs.create({ url: "chrome://extensions/shortcuts" });
};
chrome.commands.getAll().then((commands) => {
  $("shortcut").textContent = commands.find((c) => c.name === "download")?.shortcut || "not set";
});

chrome.storage.onChanged.addListener((changes) => {
  if (changes.queue) renderQueue(changes.queue.newValue);
  if (changes.folder) $("folder").textContent = changes.folder.newValue;
});
chrome.storage.local.get("queue").then(({ queue }) => renderQueue(queue ?? { paused: false, items: [] }));
loadTargets();
