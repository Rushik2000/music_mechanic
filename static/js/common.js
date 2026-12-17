// Shared helpers used by every feature. Loaded first.
const $ = id => document.getElementById(id);
const configReady = fetch("/api/config").then(r => r.json()).catch(() => ({}));

let downloading = false;
const cleanName = n => n.replace(/\.[^.]+$/, "").replace(/[\\/:*?"<>|]+/g, "").trim().replace(/\s+/g, "-") || "song";
const downloadSelectors = [];  // each feature adds its own download buttons
const dlButtons = () => document.querySelectorAll(downloadSelectors.join(","));

async function runDownload(btn, busyLabel, job) {
  if (downloading) return;  // one download at a time
  downloading = true;
  const label = btn.textContent;
  dlButtons().forEach(b => b.disabled = true);
  btn.textContent = busyLabel; btn.setAttribute("aria-busy", "true");
  try { await job(); }
  catch (err) { $("msg").textContent = "Download didn't work: " + err.message; }
  btn.textContent = label; btn.removeAttribute("aria-busy");
  dlButtons().forEach(b => b.disabled = false);
  downloading = false;
}

function save(blob, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = name; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}

// Tabs in the bottom bar
document.querySelectorAll("nav button").forEach(b => b.onclick = () => {
  document.querySelectorAll("nav button").forEach(x => {
    x.setAttribute("aria-pressed", x === b);
    document.getElementById("tab-" + x.dataset.tab).hidden = x !== b;
  });
  scrollTo(0, 0);
});
