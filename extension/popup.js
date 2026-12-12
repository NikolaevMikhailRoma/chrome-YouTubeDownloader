// The menu on the toolbar icon: download this page, the queue, the settings.
import { HOST, LABELS, finished, groupSummary, isGroup, pageTitle, progressText } from "./shared.js";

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

const open = new Set(); // groups unfolded in this popup
let shown = null; // the queue last rendered, to render again on unfolding

function renderQueue(queue) {
  shown = queue;
  const { paused, items } = queue;
  const videos = items.flatMap((i) => (isGroup(i) ? i.videos : [i]));
  const left = items.filter((i) => !finished(i)).length;
  $("count").textContent = left ? `(${left})` : "";
  $("continue").hidden = !(paused && videos.some((v) => v.status === "waiting"));
  $("empty").hidden = items.length > 0;
  $("clear").hidden = !items.some(finished);
  $("items").replaceChildren(...items.map((i) => (isGroup(i) ? groupRow(i) : row(i, `Video · ${i.title}`, true))));
}

// a finished video in the queue can be removed, an unfinished one cancelled
function action(item, removable) {
  if (!finished(item)) return button(isGroup(item) ? "Cancel all" : "Cancel", "cancel", item.id);
  return removable ? button("✕", "remove", item.id) : el("span", "", "");
}

function button(text, cmd, id) {
  const b = el("button", "", text);
  b.onclick = () => chrome.runtime.sendMessage({ cmd, id });
  return b;
}

function row(video, name, removable) {
  const li = el("li", "", "");
  const text = el("div", "", "");
  text.append(el("span", "line", name), el("span", "line sub", statusText(video)));
  li.append(text, action(video, removable));
  return li;
}

function groupRow(group) {
  const li = el("li", "", "");
  const details = el("details", "", "");
  details.open = open.has(group.id);
  details.ontoggle = () => {
    if (details.open === open.has(group.id)) return;
    if (details.open) open.add(group.id);
    else open.delete(group.id);
    renderQueue(shown);
  };
  const summary = el("summary", "", `${LABELS[group.kind]} · ${group.title}`);
  summary.append(el("span", "sub", groupSummary(group)));
  details.append(summary);
  // the videos are drawn only when unfolded: a channel can have thousands
  if (details.open) {
    const list = el("ul", "", "");
    list.append(...group.videos.map((v) => row(v, `${v.number} · ${v.title}`, false)));
    details.append(list);
  }
  li.append(details, action(group, true));
  return li;
}

function statusText(video) {
  if (video.status === "active") return progressText(video.progress);
  if (video.status === "failed") return `failed: ${video.error}`;
  if (video.status === "done") return video.existing ? "already in the folder" : "saved";
  return video.status;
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
