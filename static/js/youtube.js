// Feature: YouTube to MP3. Convert a link, then download it or send it to the Mixer.
downloadSelectors.push("#ytdl", "#ytdiscard");  // locked while a download runs
let ytHint = "Single videos only.";  // the message shown on the starting screen
document.addEventListener("mixer-busy", e => { $("ytmix").disabled = e.detail; });

configReady.then(c => {
  if (!c.max_youtube_minutes) return;
  ytHint = `Single videos only, up to ${c.max_youtube_minutes} minutes. Use content you have the right to download.`;
  if (!ytBusy && !ytId) $("ytmsg").textContent = ytHint;
});

let ytId = null, ytTitle = "", ytBusy = false;

function setYtBusy(on) {
  ytBusy = on;
  $("ytgo").disabled = on; $("yturl").disabled = on; $("ytloader").hidden = !on;
}

$("ytgo").onclick = async () => {
  if (ytBusy) return;
  const url = $("yturl").value.trim();
  if (!url) { $("ytmsg").textContent = "Paste a YouTube link first."; return; }
  setYtBusy(true);
  $("ytresult").hidden = true;
  $("ytmsg").textContent = "Fetching the audio. This usually takes under a minute.";
  try {
    if (ytId) { const old = ytId; ytId = null; fetch(`/api/songs/${old}`, {method: "DELETE"}).catch(() => {}); }
    let res = await fetch("/api/youtube", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({url})});
    let data = await res.json();
    if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "That doesn't look like a valid link.");
    ytId = data.id;
    do {
      await new Promise(r => setTimeout(r, 1500));
      res = await fetch(`/api/songs/${ytId}`); data = await res.json();
      if (!res.ok || data.status === "error") throw new Error(data.detail || "Something went wrong.");
    } while (data.status !== "ready");
    ytTitle = data.title; $("yttitle").textContent = ytTitle;
    $("ytresult").hidden = false; $("ytmsg").textContent = "Ready.";
  } catch (err) {
    $("ytmsg").textContent = "That didn't work: " + err.message;
  }
  setYtBusy(false);
};

$("ytdl").onclick = () => {
  const id = ytId, title = ytTitle;
  if (!id) return;
  runDownload($("ytdl"), "Preparing…", async () => {
    const res = await fetch(`/api/youtube/${id}/mp3`);
    if (!res.ok) throw new Error("the MP3 is no longer available. Convert the link again.");
    save(await res.blob(), `${cleanName(title)}.mp3`);
  });
};

$("ytmix").onclick = () => {
  if (!ytId || busy) return;
  const id = ytId, title = ytTitle;
  songName = cleanName(title);
  document.querySelector('nav button[data-tab="mixer"]').click();
  runMixer(async () => {
    const res = await fetch(`/api/youtube/${id}/mixer`, {method: "POST"});
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail);
    return data.id;
  }, title);
};

$("ytdiscard").onclick = async () => {
  if (!ytId || ytBusy) return;
  const old = ytId;
  ytId = null; ytTitle = "";
  $("ytresult").hidden = true;
  $("yturl").value = "";
  $("ytmsg").textContent = ytHint;
  $("yturl").focus();
  try { await fetch(`/api/songs/${old}`, {method: "DELETE"}); } catch {}
};
