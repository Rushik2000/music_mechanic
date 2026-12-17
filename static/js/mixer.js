// Feature: Mixer. Upload a song, split it into stems, mix them, download MP3s.
let maxMb = 50;
let songName = "song";  // used to name downloaded files
downloadSelectors.push("#links button", "#export");

configReady.then(c => {
  if (!c.max_upload_mb) return;
  maxMb = c.max_upload_mb;
  if (!busy && !currentId) $("msg").textContent = `MP3, WAV, FLAC or M4A, up to ${maxMb} MB.`;
});

function setBusy(on) {
  busy = on;
  const input = document.getElementById("file");
  input.disabled = on;
  input.parentElement.classList.toggle("busy", on);
  document.getElementById("addText").textContent = on ? "processing…" : "add a song";
  document.getElementById("loader").hidden = !on;
  document.dispatchEvent(new CustomEvent("mixer-busy", {detail: on}));  // other features listen
}

const NAMES = {vocals:"#d6456a", drums:"#e09a1f", bass:"#6b55c9", other:"#2f9e6e"};
let ctx, tracks = [], sources = [], offset = 0, startedAt = 0, playing = false, duration = 0, busy = false;

const level = t => {
  const solo = tracks.some(x => x.solo);
  if (t.mute || (solo && !t.solo)) return 0;
  return t.volume * (t.name === "vocals" ? 1 : +$("music").value);
};
const update = () => tracks.forEach(t => t.gain.gain.setTargetAtTime(level(t), ctx.currentTime, 0.02));
const position = () => playing ? Math.min(offset + ctx.currentTime - startedAt, duration) : offset;

function stop() {
  offset = position(); playing = false;
  sources.forEach(s => s.stop()); sources = [];
  $("play").textContent = "Play";
}
function play() {
  if (offset >= duration) offset = 0;
  ctx.resume();
  const when = ctx.currentTime + 0.05;  // same start time keeps stems in sync
  sources = tracks.map(t => {
    const s = ctx.createBufferSource();
    s.buffer = t.buffer; s.connect(t.gain); s.start(when, offset);
    return s;
  });
  startedAt = when; playing = true; $("play").textContent = "Pause";
}
$("play").onclick = () => playing ? stop() : play();
$("seek").oninput = e => { const was = playing; if (was) stop(); offset = +e.target.value; if (was) play(); };
$("music").oninput = e => { $("mval").textContent = Math.round(e.target.value * 100) + "%"; update(); };
setInterval(() => {
  if (!ctx) return;
  const p = Math.max(0, position());
  if (playing && p >= duration) stop();
  $("seek").value = p;
  $("time").textContent = `${Math.floor(p / 60)}:${String(Math.floor(p % 60)).padStart(2, "0")}`;
}, 200);

function channel(t) {
  const row = document.createElement("div");
  row.className = "ch"; row.style.setProperty("--c", NAMES[t.name]);
  const label = t.name === "other" ? "Other" : t.name[0].toUpperCase() + t.name.slice(1);
  row.innerHTML = `<b>${label}</b><input type="range" min="0" max="1.5" step="0.01" value="1" aria-label="${label} volume"><span>100%</span><button aria-pressed="false">Mute</button><button aria-pressed="false">Solo</button>`;
  const [slider, mute, solo] = row.querySelectorAll("input,button");
  slider.oninput = () => { t.volume = +slider.value; row.querySelector("span").textContent = Math.round(t.volume * 100) + "%"; update(); };
  for (const [button, key] of [[mute, "mute"], [solo, "solo"]])
    button.onclick = () => { t[key] = !t[key]; button.setAttribute("aria-pressed", t[key]); update(); };
  $("channels").append(row);
}

let currentId = null;

async function load(id) {
  const loaded = [];
  for (const name of Object.keys(NAMES)) {
    const res = await fetch(`/api/songs/${id}/${name}`);
    if (!res.ok) throw new Error(`Could not load ${name}.`);
    const buffer = await ctx.decodeAudioData(await res.arrayBuffer());
    const gain = ctx.createGain(); gain.connect(ctx.destination);
    loaded.push({name, buffer, gain, volume: 1, mute: false, solo: false});
  }
  currentId = id; tracks = loaded; offset = 0; duration = tracks[0].buffer.duration;
  $("seek").max = duration; $("music").value = 1; $("mval").textContent = "100%";
  $("channels").innerHTML = ""; tracks.forEach(channel);
  $("links").innerHTML = "Download a single stem: " + [...Object.keys(NAMES), "instrumental"].map(n => `<button data-dl="${n}">${n === "instrumental" ? "instrumental (no vocals)" : n}</button>`).join("");
  $("mixer").hidden = false;
  $("remove").hidden = false;
}

async function runMixer(getId, label) {
  if (busy) return;
  setBusy(true);
  ctx = ctx || new AudioContext();
  if (playing) stop();
  $("mixer").hidden = true;
  $("remove").hidden = true;
  $("msg").textContent = "Preparing your song";
  try {
    if (currentId) {  // a new song replaces the old one, so delete the old files
      const oldId = currentId;
      currentId = null; tracks.forEach(t => t.gain.disconnect()); tracks = [];
      try { await fetch(`/api/songs/${oldId}`, {method: "DELETE"}); } catch {}
    }
    const id = await getId(); currentId = id;
    $("msg").textContent = "Splitting the song. This can take several minutes without a GPU.";
    let res, data;
    do {
      await new Promise(r => setTimeout(r, 2000));
      res = await fetch(`/api/songs/${id}`); data = await res.json();
      if (!res.ok || data.status === "error") throw new Error(data.detail);
    } while (data.status !== "done");
    $("msg").textContent = "Loading stems";
    await load(id);
    $("msg").textContent = label;
  } catch (err) {
    $("msg").textContent = "That didn't work: " + err.message;
  }
  setBusy(false);
}

$("file").onchange = async e => {
  const file = e.target.files[0];
  if (!file || busy) return;
  if (file.size > maxMb * 1024 * 1024) {
    $("msg").textContent = `That file is ${(file.size / 1048576).toFixed(1)} MB. The limit is ${maxMb} MB.`;
    e.target.value = "";
    return;
  }
  songName = cleanName(file.name);
  await runMixer(async () => {
    const body = new FormData(); body.append("file", file);
    const res = await fetch("/api/songs", {method: "POST", body});
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail);
    return data.id;
  }, file.name);
  e.target.value = "";
};

$("remove").onclick = async () => {
  if (!currentId || !confirm("Remove this song and delete its files?")) return;
  $("remove").disabled = true;
  if (playing) stop();
  try {
    const res = await fetch(`/api/songs/${currentId}`, {method: "DELETE"});
    if (!res.ok) throw new Error((await res.json()).detail);
    tracks.forEach(t => t.gain.disconnect());
    tracks = []; currentId = null; offset = 0; duration = 0;
    $("channels").innerHTML = ""; $("links").innerHTML = "";
    $("mixer").hidden = true;
    $("remove").hidden = true;
    $("msg").textContent = "Song removed. Add another one.";
  } catch (err) {
    $("msg").textContent = "Couldn't remove the song: " + err.message;
  }
  $("remove").disabled = false;
};

function wav(buf) {
  const n = buf.length, ch = buf.numberOfChannels, size = n * ch * 2;
  const v = new DataView(new ArrayBuffer(44 + size));
  const text = (o, s) => [...s].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)));
  text(0, "RIFF"); v.setUint32(4, 36 + size, true); text(8, "WAVEfmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, ch, true);
  v.setUint32(24, buf.sampleRate, true); v.setUint32(28, buf.sampleRate * ch * 2, true);
  v.setUint16(32, ch * 2, true); v.setUint16(34, 16, true); text(36, "data"); v.setUint32(40, size, true);
  const data = [...Array(ch)].map((_, c) => buf.getChannelData(c));
  let o = 44;
  for (let i = 0; i < n; i++) for (let c = 0; c < ch; c++, o += 2)
    v.setInt16(o, Math.max(-1, Math.min(1, data[c][i])) * 32767, true);
  return new Blob([v], {type: "audio/wav"});
}

$("links").onclick = e => {
  const b = e.target.closest("button[data-dl]");
  if (!b || !currentId) return;
  const name = b.dataset.dl, id = currentId;
  runDownload(b, "Preparing…", async () => {
    const res = await fetch(`/api/songs/${id}/${name}/mp3`);
    if (!res.ok) throw new Error("the MP3 could not be created.");
    save(await res.blob(), `${songName}-${name}.mp3`);
  });
};

$("export").onclick = () => runDownload($("export"), "Preparing MP3…", async () => {
  const first = tracks[0].buffer;
  const off = new OfflineAudioContext(2, first.length, first.sampleRate);
  tracks.forEach(t => {
    const src = off.createBufferSource(), g = off.createGain();
    src.buffer = t.buffer; g.gain.value = level(t);
    src.connect(g).connect(off.destination); src.start();
  });
  const body = new FormData(); body.append("file", wav(await off.startRendering()), "mix.wav");
  const res = await fetch("/api/mp3", {method: "POST", body});
  if (!res.ok) throw new Error("MP3 conversion failed.");
  save(await res.blob(), `${songName}-mix.mp3`);
});
