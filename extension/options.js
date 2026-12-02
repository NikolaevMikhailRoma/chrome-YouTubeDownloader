const HOST = "com.nikolaev.youtube_downloader";
const $ = (id) => document.getElementById(id);

async function ask(msg) {
  try {
    const reply = await chrome.runtime.sendNativeMessage(HOST, msg);
    if (reply.type === "error") throw new Error(reply.text);
    $("error").textContent = "";
    return reply;
  } catch (e) {
    $("error").textContent = e.message;
    return null;
  }
}

async function load() {
  const saved = await chrome.storage.local.get(["folder", "video", "audio"]);
  const defaults = await ask({ cmd: "config" });
  if (!defaults) return;
  $("folder").textContent = saved.folder ?? defaults.folder;
  $("video").value = saved.video ?? defaults.video;
  $("audio").value = saved.audio ?? defaults.audio;
}

$("choose").onclick = async () => {
  const reply = await ask({ cmd: "pick_folder" });
  if (reply?.type !== "folder") return;
  await chrome.storage.local.set({ folder: reply.path });
  $("folder").textContent = reply.path;
};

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
load();
